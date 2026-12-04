#ifndef OFSV3_PAPER_ENGINE
#define OFSV3_PAPER_ENGINE

#include "Logger.mqh"

struct SConfig
{
   //--- 공통
   string         Symbol;              // 심볼 (GOLD/XAUUSD.s)
   ENUM_TIMEFRAMES Timeframe;          // 타임프레임 (PERIOD_M15)
   int            Magic;               // 매직 넘버
   bool           DryRun;              // true=시뮬만, false=실주문(Phase 9에서는 무조건 true)
   int            MaxPositions;        // 최대 동시 포지션 (3)
   double         RiskPerTradePct;     // 거래당 위험 % (0.25%)
   bool           Compounding;         // 복리 여부 (true)
   double         InitialBalance;      // 초기 자본 (10000.0)
   double         MaxDailyLossPct;     // 일일 최대 손실 % (1.0%)
   double         MaxEquityDrawdownPct;// 최대 에쿼티 낙폭 % (5.0%)
   double         VolumeStep;          // 랏 스텝 (0.01)
   double         VolumeMin;           // 최소 랏 (0.01)
   double         VolumeMax;           // 최대 랏 (50.0)
   int            Leverage;            // 레버리지 (1000)

   //--- ADX 레짐 분류 (Phase 8h)
   int            AdxPeriod;           // 14
   double         AdxThreshold;        // 30.0 (Phase 8h: 상향)
   double         AdxPersistence;      // 25.0 (이전 봉 ADX 최소값, 추세 지속성 확인)
   double         AtrMin;              // 5.0 (최소 ATR, 너무 조용한 장 회피)
   double         AtrMax;              // 25.0 (최대 ATR, 너무 변동성 큰 장 회피)

   //--- 추세 레짐 (ADX >= 30, ATR 5-25) - Phase 8h
   int            TrendLookback;       // 100 (브레이크아웃, Phase 8h: 100)
   double         TrendAtrStopMult;    // 1.5 (SL = 1.5 ATR, Phase 8h)
   double         TrendTrailingMult;   // 2.0 (트레일링 = 2.0 ATR, Phase 8h)
   double         TrendTp1RMult;       // 1.0 (TP1 = 1.0 ATR, Phase 8h)
   double         TrendTp1Ratio;       // 0.5 (TP1 50% 청산, Phase 8h)
   double         TrendTp2RMult;       // 3.0 (TP2 = 3.0 ATR, Phase 8h)
   int            TrendMaxHoldBars;    // 96 (최대 보유 24시간, Phase 8h)

   double SlippagePoints;
   double CommissionPerLot;
   int SwapTripleWeekday;
};


struct SPosition
{
   long   Ticket;
   int    Direction;
   double Volume;
   double EntryPrice;
   double StopLoss;
   double Tp1Price;
   double Tp2Price;
   int    EntryBarIndex;
   double ExtremePrice;
   bool   Tp1Taken;
   double SwapAccum;
   double CommissionRemaining;
   double MarginRemaining;
};

class CEngine
{
private:
   SConfig   m_cfg;
   CLogger   m_logger;
   SPosition m_positions[];
   long      m_next_ticket;
   int       m_handle_adx;
   int       m_handle_atr;
   datetime  m_last_bar_time;
   datetime  m_day;
   int       m_bar_index;
   double    m_atr;
   double    m_point;
   double    m_tick_size;
   double    m_lot_step;
   double    m_lot_min;
   double    m_lot_max;
   double    m_lot_limit;
   long      m_account_leverage;
   double    m_balance;
   double    m_equity;
   double    m_margin;
   double    m_day_start_equity;
   double    m_peak_equity;
   bool      m_day_blocked;
   bool      m_mdd_halted;
   bool      m_ready;
   bool      m_log_failed;
   bool      m_swap_points;
   MqlTick   m_tick;

   double LotFloor(const double volume)
   {
      return NormalizeDouble(MathFloor(volume / m_lot_step + 1e-8) * m_lot_step, 8);
   }

   ENUM_ORDER_TYPE Side(const int direction)
   {
      return direction > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   }

   double ExitQuote(const int direction)
   {
      return direction > 0 ? m_tick.bid : m_tick.ask;
   }

   double FillPrice(const double quote, const int trade_side)
   {
      double ticks = (quote + trade_side * m_cfg.SlippagePoints * m_point) / m_tick_size;
      double rounded = trade_side > 0 ? MathCeil(ticks - 1e-8) : MathFloor(ticks + 1e-8);
      return PriceToTick(rounded * m_tick_size);
   }

   double ExitFill(const int direction)
   {
      return FillPrice(ExitQuote(direction), -direction);
   }

   double PriceToTick(const double price)
   {
      return NormalizeDouble(MathRound(price / m_tick_size) * m_tick_size,
                             (int)SymbolInfoInteger(m_cfg.Symbol, SYMBOL_DIGITS));
   }

   void Log(const EVENT_TYPE kind, const string reason, const long ticket = 0,
            const int direction = 0, const double price = 0, const double lots = 0,
            const double sl = 0, const double tp = 0, const double gross = 0,
            const double swap = 0, const double commission = 0, const double quote = 0)
   {
      if(!m_logger.Write(m_tick.time, kind, m_cfg.Symbol, m_cfg.Magic, ticket, direction,
                         price, lots, sl, tp, gross, swap, commission, m_equity, m_balance,
                         m_margin, quote, (m_tick.ask - m_tick.bid) / m_point, reason))
         m_log_failed = true;
   }

   bool MarkEquity()
   {
      double unrealized = 0;
      for(int i = 0; i < ArraySize(m_positions); i++)
      {
         SPosition pos = m_positions[i];
         double profit = 0;
         if(!OrderCalcProfit(Side(pos.Direction), m_cfg.Symbol, pos.Volume,
                             pos.EntryPrice, ExitFill(pos.Direction), profit))
         {
            Log(EVT_ERROR, "mark_profit_failed", pos.Ticket);
            return false;
         }
         unrealized += profit + pos.SwapAccum;
      }
      m_equity = m_balance + unrealized;
      m_peak_equity = MathMax(m_peak_equity, m_equity);
      if(!m_mdd_halted && m_equity <= m_peak_equity * (1.0 - m_cfg.MaxEquityDrawdownPct / 100.0))
      {
         m_mdd_halted = true;
         Log(EVT_RISK_BLOCK, "max_drawdown");
      }
      if(!m_day_blocked && m_equity <= m_day_start_equity * (1.0 - m_cfg.MaxDailyLossPct / 100.0))
      {
         m_day_blocked = true;
         Log(EVT_RISK_BLOCK, "daily_loss");
      }
      return true;
   }

   void CheckDayChange()
   {
      MqlDateTime stamp;
      TimeToStruct(m_tick.time, stamp);
      stamp.hour = 0;
      stamp.min = 0;
      stamp.sec = 0;
      datetime day = StructToTime(stamp);
      if(day <= m_day)
         return;
      if(m_day == 0)
      {
         m_day = day;
         return;
      }

      // The last mark before rollover is the baseline for the new risk day.
      m_day_start_equity = m_equity;
      m_day_blocked = false;
      for(datetime rollover = m_day + 86400; rollover <= day; rollover += 86400)
      {
         TimeToStruct(rollover, stamp);
         if(stamp.day_of_week == 0 || stamp.day_of_week == 6 || !m_swap_points)
            continue;
         double multiplier = stamp.day_of_week == m_cfg.SwapTripleWeekday ? 3.0 : 1.0;
         for(int i = 0; i < ArraySize(m_positions); i++)
         {
            SPosition pos = m_positions[i];
            double points = SymbolInfoDouble(m_cfg.Symbol, pos.Direction > 0 ? SYMBOL_SWAP_LONG : SYMBOL_SWAP_SHORT);
            double quote = ExitQuote(pos.Direction);
            double swap = 0;
            if(points == 0)
               continue;
            if(!OrderCalcProfit(Side(pos.Direction), m_cfg.Symbol, pos.Volume, quote,
                                quote + pos.Direction * points * multiplier * m_point, swap))
            {
               m_log_failed = true;
               Log(EVT_ERROR, "swap_conversion_failed", pos.Ticket);
               continue;
            }
            m_positions[i].SwapAccum += swap;
            Log(EVT_SWAP, "modeled_server_midnight", pos.Ticket, pos.Direction, 0, pos.Volume, 0, 0, 0, swap);
         }
      }
      m_day = day;
   }

   bool ReadEntryInputs(MqlRates &closed, double &upper, double &lower,
                        double &adx, double &adx_prev, double &atr)
   {
      int count = m_cfg.TrendLookback + 1;
      MqlRates rates[];
      ArraySetAsSeries(rates, true);
      if(CopyRates(m_cfg.Symbol, m_cfg.Timeframe, 1, count, rates) != count)
         return false;

      double adx_values[];
      ArraySetAsSeries(adx_values, true);
      double atr_value[1];
      if(CopyBuffer(m_handle_adx, 0, 1, 2, adx_values) != 2 ||
         CopyBuffer(m_handle_atr, 0, 1, 1, atr_value) != 1)
         return false;

      closed = rates[0];
      upper = rates[1].high;
      lower = rates[1].low;
      // rates[0] is the signal candle, and the range begins one candle earlier.
      for(int i = 2; i < count; i++)
      {
         upper = MathMax(upper, rates[i].high);
         lower = MathMin(lower, rates[i].low);
      }
      adx = adx_values[0];
      adx_prev = adx_values[1];
      atr = atr_value[0];
      return MathIsValidNumber(adx) && MathIsValidNumber(adx_prev) &&
             MathIsValidNumber(atr) && adx != EMPTY_VALUE &&
             adx_prev != EMPTY_VALUE && atr != EMPTY_VALUE && atr > 0;
   }

   void OpenPosition(const int direction, const double signal_price)
   {
      long ticket = m_next_ticket++;
      double quote = direction > 0 ? m_tick.ask : m_tick.bid;
      Log(EVT_SIGNAL, "breakout_close", ticket, direction, signal_price);
      if(m_day_blocked || m_mdd_halted || m_log_failed || ArraySize(m_positions) >= m_cfg.MaxPositions)
      {
         Log(EVT_RISK_BLOCK, "entry_blocked", ticket, direction);
         return;
      }

      double entry = FillPrice(quote, direction);
      double stop = PriceToTick(entry - direction * m_atr * m_cfg.TrendAtrStopMult);
      double loss_at_stop = 0;
      double stop_fill = FillPrice(stop, -direction);
      if(stop <= 0 || direction * (entry - stop) <= 0 ||
         !OrderCalcProfit(Side(direction), m_cfg.Symbol, 1.0, entry, stop_fill, loss_at_stop) ||
         loss_at_stop >= 0)
      {
         Log(EVT_ERROR, "stop_profit_calculation_failed", ticket, direction);
         return;
      }

      double sizing_equity = m_cfg.Compounding ? m_equity : m_cfg.InitialBalance;
      double risk_cash = MathMin(sizing_equity, m_equity) * m_cfg.RiskPerTradePct / 100.0;
      double capacity = m_lot_max;
      if(m_lot_limit > 0)
      {
         double open_lots = 0;
         for(int i = 0; i < ArraySize(m_positions); i++)
            if(m_positions[i].Direction == direction)
               open_lots += m_positions[i].Volume;
         capacity = MathMin(capacity, MathMax(0, m_lot_limit - open_lots));
      }
      double lots = LotFloor(MathMin(capacity, risk_cash / (-loss_at_stop + m_cfg.CommissionPerLot)));
      if(lots < m_lot_min)
      {
         Log(EVT_RISK_BLOCK, "below_minimum_volume", ticket, direction);
         return;
      }

      double margin = 0;
      if(!OrderCalcMargin(Side(direction), m_cfg.Symbol, lots, entry, margin) || margin <= 0)
      {
         Log(EVT_ERROR, "margin_calculation_failed", ticket, direction);
         return;
      }
      // Use the broker margin as a floor. A lower configured leverage raises the model margin.
      margin *= MathMax(1.0, (double)m_account_leverage / m_cfg.Leverage);
      double commission = lots * m_cfg.CommissionPerLot;
      if(margin + commission > (m_equity - m_margin) * 0.9)
      {
         Log(EVT_RISK_BLOCK, "insufficient_virtual_margin", ticket, direction);
         return;
      }

      SPosition pos;
      pos.Ticket = ticket;
      pos.Direction = direction;
      pos.Volume = lots;
      pos.EntryPrice = entry;
      pos.StopLoss = stop;
      pos.Tp1Price = PriceToTick(entry + direction * m_atr * m_cfg.TrendTp1RMult);
      pos.Tp2Price = PriceToTick(entry + direction * m_atr * m_cfg.TrendTp2RMult);
      pos.EntryBarIndex = m_bar_index;
      pos.ExtremePrice = ExitQuote(direction);
      pos.Tp1Taken = false;
      pos.SwapAccum = 0;
      pos.CommissionRemaining = commission;
      pos.MarginRemaining = margin;
      int index = ArraySize(m_positions);
      if(ArrayResize(m_positions, index + 1) != index + 1)
      {
         Log(EVT_ERROR, "position_allocation_failed", ticket, direction);
         return;
      }
      m_positions[index] = pos;
      m_balance -= commission;
      m_equity -= commission;
      m_margin += margin;
      MarkEquity();
      Log(EVT_FILL, "simulated_entry", ticket, direction, entry, lots, stop,
          pos.Tp1Price, 0, 0, commission, quote);
   }

   bool ClosePosition(const int index, const double volume, const string reason)
   {
      SPosition pos = m_positions[index];
      double quote = ExitQuote(pos.Direction);
      double fill = ExitFill(pos.Direction);
      double gross = 0;
      if(!OrderCalcProfit(Side(pos.Direction), m_cfg.Symbol, volume, pos.EntryPrice, fill, gross))
      {
         Log(EVT_ERROR, "exit_profit_calculation_failed", pos.Ticket);
         return false;
      }

      double fraction = volume / pos.Volume;
      double swap = pos.SwapAccum * fraction;
      double commission = pos.CommissionRemaining * fraction;
      double margin = pos.MarginRemaining * fraction;
      m_balance += gross + swap;
      m_margin = MathMax(0, m_margin - margin);
      if(volume >= pos.Volume - m_lot_step * 1e-6)
         ArrayRemove(m_positions, index, 1);
      else
      {
         m_positions[index].Volume = NormalizeDouble(pos.Volume - volume, 8);
         m_positions[index].SwapAccum -= swap;
         m_positions[index].CommissionRemaining -= commission;
         m_positions[index].MarginRemaining -= margin;
      }
      MarkEquity();
      double target = reason == "TP1" ? pos.Tp1Price : (reason == "TP2" ? pos.Tp2Price : 0);
      Log(EVT_EXIT, reason, pos.Ticket, pos.Direction, fill, volume, pos.StopLoss,
          target, gross, swap, commission, quote);
      return true;
   }

   void ManagePositions()
   {
      for(int i = ArraySize(m_positions) - 1; i >= 0; i--)
      {
         SPosition pos = m_positions[i];
         int direction = pos.Direction;
         double quote = ExitQuote(direction);
         if(direction * (quote - pos.StopLoss) <= 0)
         {
            ClosePosition(i, pos.Volume, "STOP");
            continue;
         }
         if(m_bar_index - pos.EntryBarIndex >= m_cfg.TrendMaxHoldBars)
         {
            ClosePosition(i, pos.Volume, "MAX_HOLD");
            continue;
         }
         if(!pos.Tp1Taken && direction * (quote - pos.Tp1Price) >= 0)
         {
            double partial = LotFloor(pos.Volume * m_cfg.TrendTp1Ratio);
            if(partial >= m_lot_min && pos.Volume - partial + m_lot_step * 1e-6 >= m_lot_min)
            {
               if(!ClosePosition(i, partial, "TP1"))
                  continue;
               m_positions[i].Tp1Taken = true;
               m_positions[i].StopLoss = direction > 0 ? MathMax(pos.StopLoss, pos.EntryPrice)
                                                       : MathMin(pos.StopLoss, pos.EntryPrice);
            }
         }

         // A minimum-size position cannot split at TP1 and exits whole at TP2.
         if(direction * (quote - pos.Tp2Price) >= 0)
         {
            ClosePosition(i, m_positions[i].Volume, "TP2");
            continue;
         }
         m_positions[i].ExtremePrice = direction > 0 ? MathMax(pos.ExtremePrice, quote)
                                                     : MathMin(pos.ExtremePrice, quote);
         if(m_positions[i].Tp1Taken && m_atr > 0)
         {
            double trail = PriceToTick(m_positions[i].ExtremePrice - direction * m_atr * m_cfg.TrendTrailingMult);
            if(trail > 0 && direction * (trail - m_positions[i].StopLoss) > 0)
               m_positions[i].StopLoss = trail;
         }
      }
   }

public:
   CEngine(const SConfig &cfg)
   {
      m_cfg = cfg;
      m_next_ticket = 1;
      m_handle_adx = INVALID_HANDLE;
      m_handle_atr = INVALID_HANDLE;
      m_last_bar_time = 0;
      m_day = 0;
      m_bar_index = 0;
      m_atr = 0;
      m_balance = cfg.InitialBalance;
      m_equity = m_balance;
      m_margin = 0;
      m_day_start_equity = m_balance;
      m_peak_equity = m_balance;
      m_day_blocked = false;
      m_mdd_halted = false;
      m_ready = false;
      m_log_failed = false;
      ZeroMemory(m_tick);
   }

   ~CEngine()
   {
      if(m_ready && m_tick.time > 0)
         Log(EVT_END, "run_finished");
      if(m_handle_adx != INVALID_HANDLE)
         IndicatorRelease(m_handle_adx);
      if(m_handle_atr != INVALID_HANDLE)
         IndicatorRelease(m_handle_atr);
   }

   bool Init()
   {
      if(!m_cfg.DryRun || m_cfg.Symbol != _Symbol || m_cfg.Timeframe != _Period ||
         m_cfg.InitialBalance <= 0 || m_cfg.RiskPerTradePct <= 0 || m_cfg.RiskPerTradePct > 100 ||
         m_cfg.MaxDailyLossPct <= 0 || m_cfg.MaxDailyLossPct > 100 ||
         m_cfg.MaxEquityDrawdownPct <= 0 || m_cfg.MaxEquityDrawdownPct > 100 ||
         m_cfg.MaxPositions <= 0 || m_cfg.Leverage <= 0 ||
         m_cfg.AdxPeriod <= 0 || m_cfg.AtrMin < 0 || m_cfg.AtrMax < m_cfg.AtrMin ||
         m_cfg.TrendLookback < 1 || m_cfg.TrendAtrStopMult <= 0 ||
         m_cfg.TrendTrailingMult <= 0 || m_cfg.TrendTp1RMult <= 0 ||
         m_cfg.TrendTp2RMult <= m_cfg.TrendTp1RMult ||
         m_cfg.TrendTp1Ratio <= 0 || m_cfg.TrendTp1Ratio >= 1 || m_cfg.TrendMaxHoldBars <= 0 ||
         m_cfg.SlippagePoints < 0 || m_cfg.CommissionPerLot < 0 ||
         m_cfg.SwapTripleWeekday < 1 || m_cfg.SwapTripleWeekday > 5)
      {
         Print("Invalid paper configuration: use DRY_RUN and match the chart/tester symbol and timeframe.");
         return false;
      }

      m_point = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_POINT);
      m_tick_size = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_TRADE_TICK_SIZE);
      m_lot_step = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_VOLUME_STEP);
      m_account_leverage = AccountInfoInteger(ACCOUNT_LEVERAGE);
      if(m_point <= 0 || m_tick_size <= 0 || m_lot_step <= 0 || m_account_leverage <= 0 ||
         m_cfg.VolumeMin <= 0 || m_cfg.VolumeMax < m_cfg.VolumeMin ||
         m_cfg.VolumeStep < m_lot_step - 1e-8 ||
         MathAbs(m_cfg.VolumeStep / m_lot_step - MathRound(m_cfg.VolumeStep / m_lot_step)) > 1e-6)
      {
         Print("Invalid symbol specification or configured volume increment.");
         return false;
      }
      m_lot_step = m_cfg.VolumeStep;
      double broker_min = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_VOLUME_MIN);
      double broker_max = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_VOLUME_MAX);
      m_lot_min = MathMax(m_cfg.VolumeMin, broker_min);
      m_lot_max = MathMin(m_cfg.VolumeMax, broker_max);
      m_lot_limit = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_VOLUME_LIMIT);
      if(broker_min <= 0 || broker_max < broker_min || LotFloor(m_lot_max) < m_lot_min)
         return false;

      long swap_mode = SymbolInfoInteger(m_cfg.Symbol, SYMBOL_SWAP_MODE);
      m_swap_points = swap_mode == SYMBOL_SWAP_MODE_POINTS;
      if(swap_mode != SYMBOL_SWAP_MODE_DISABLED && !m_swap_points &&
         (SymbolInfoDouble(m_cfg.Symbol, SYMBOL_SWAP_LONG) != 0 || SymbolInfoDouble(m_cfg.Symbol, SYMBOL_SWAP_SHORT) != 0))
      {
         Print("This simulator supports disabled or points-based swaps.");
         return false;
      }

      m_handle_adx = iADX(m_cfg.Symbol, m_cfg.Timeframe, m_cfg.AdxPeriod);
      m_handle_atr = iATR(m_cfg.Symbol, m_cfg.Timeframe, 14);
      if(m_handle_adx == INVALID_HANDLE || m_handle_atr == INVALID_HANDLE)
      {
         Print("Indicator initialization failed: ", GetLastError());
         return false;
      }
      m_ready = m_logger.Init(m_cfg.Symbol, m_cfg.Magic);
      return m_ready;
   }

   void OnTick()
   {
      if(!SymbolInfoTick(m_cfg.Symbol, m_tick) || m_tick.time <= 0 ||
         m_tick.bid <= 0 || m_tick.ask < m_tick.bid)
         return;
      datetime bar_time = iTime(m_cfg.Symbol, m_cfg.Timeframe, 0);
      if(m_day == 0)
      {
         string inputs = StringFormat(
            "tf=%s lookback=%d adx_period=%d adx=%.4f adx_prev=%.4f atr=[%.4f,%.4f] sl=%.4f trail=%.4f tp1=%.4f tp1_ratio=%.4f tp2=%.4f max_hold=%d risk=%.4f day_loss=%.4f mdd=%.4f max_positions=%d compounding=%d volume=[%.8f,%.8f,%.8f] leverage=%d commission=%.4f slip_points=%.4f triple_day=%d",
            EnumToString(m_cfg.Timeframe), m_cfg.TrendLookback, m_cfg.AdxPeriod, m_cfg.AdxThreshold,
            m_cfg.AdxPersistence, m_cfg.AtrMin, m_cfg.AtrMax, m_cfg.TrendAtrStopMult,
            m_cfg.TrendTrailingMult, m_cfg.TrendTp1RMult, m_cfg.TrendTp1Ratio,
            m_cfg.TrendTp2RMult, m_cfg.TrendMaxHoldBars, m_cfg.RiskPerTradePct, m_cfg.MaxDailyLossPct,
            m_cfg.MaxEquityDrawdownPct, m_cfg.MaxPositions, (int)m_cfg.Compounding,
            m_lot_min, m_lot_max, m_lot_step, m_cfg.Leverage,
            m_cfg.CommissionPerLot, m_cfg.SlippagePoints, m_cfg.SwapTripleWeekday);
         Log(EVT_START, inputs);
      }
      CheckDayChange();
      if(m_last_bar_time == 0)
      {
         // Attaching during a candle does not execute the preceding signal late.
         m_last_bar_time = bar_time;
         return;
      }
      bool new_bar = bar_time > m_last_bar_time;
      MqlRates closed;
      double upper = 0, lower = 0, adx = 0, adx_prev = 0, atr = 0;
      bool entry_data = new_bar && ReadEntryInputs(closed, upper, lower, adx, adx_prev, atr);
      if(new_bar)
      {
         m_bar_index++;
         m_last_bar_time = bar_time;
         if(!entry_data && ArraySize(m_positions) > 0)
            Log(EVT_ERROR, "closed_bar_indicators_unavailable");
      }
      if(entry_data)
         m_atr = atr;

      // Manage active positions on each tick, even if entry data or risk limits block trading.
      ManagePositions();
      bool marked = MarkEquity();
      if(new_bar && marked)
         Log(EVT_DAILY, "bar_snapshot");
      if(!entry_data || !marked || atr < m_cfg.AtrMin || atr > m_cfg.AtrMax ||
         adx < m_cfg.AdxThreshold || adx_prev < m_cfg.AdxPersistence)
         return;

      int direction = closed.close > upper ? 1 : (closed.close < lower ? -1 : 0);
      if(direction != 0)
         OpenPosition(direction, closed.close);
   }
};

#endif
