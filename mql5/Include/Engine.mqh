#ifndef OFSV3_PAPER_ENGINE
#define OFSV3_PAPER_ENGINE

#include "Logger.mqh"
#include "ReelRules.mqh"

enum ENUM_REEL_ENTRY_POLICY
{
   REEL_ENTRY_NEXT_BAR_MARKET = 0,  // A: 다음 봉 첫 시장가
   REEL_ENTRY_TOUCH_LIMIT    = 1,  // B: 경계 재접촉 지정가
   REEL_ENTRY_INTRABAR_BREAK = 2   // C: 봉중 돌파 주문
};

struct SConfig
{
   ENUM_PAPER_PROFILE Profile;
   ENUM_REEL_ENTRY_POLICY ReelEntryPolicy;
   int    ReelLimitExpiryBars;
   bool UseWicks, AutoLot, UseSession;
   double GridATR, BasketDistance, BaseLot, ReferenceBalance;
   int Layers, SessionEnd, ServerUtcMinutes;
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
   bool   Grid;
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

struct SPendingLimitOrder
{
   long   Ticket;
   int    Direction;
   double LimitPrice;
   int    SignalBarIndex;
   int    ExpiryBarIndex;
   double UpperBoundary;
   double LowerBoundary;
};

class CEngine
{
private:
   SConfig   m_cfg;
   CLogger   m_logger;
   CReelIndicators m_reel;
   datetime  m_indicator_time;
   double    m_center, m_spacing;
   double    m_exit_long, m_exit_short;
   SPosition m_positions[];
   SPendingLimitOrder m_pending_limits[];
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

   // Apply missed bars to indicator state, but never emit historical orders.
   bool UpdateReelIndicators(const datetime closed_time)
   {
      if(m_indicator_time == closed_time) return m_reel.Ready();
      int available = Bars(m_cfg.Symbol, m_cfg.Timeframe) - 1;
      int limit = (int)TerminalInfoInteger(TERMINAL_MAXBARS) - 1;
      int count = (int)MathMin(available, limit);
      bool reseed = true;
      if(m_indicator_time > 0)
      {
         int shift = iBarShift(m_cfg.Symbol, m_cfg.Timeframe, m_indicator_time, true);
         if(shift >= 2 && shift <= count + 1)
         {
            count = shift - 1;
            reseed = false;
         }
      }
      MqlRates history[];
      if(count < 1 || CopyRates(m_cfg.Symbol, m_cfg.Timeframe, 1, count, history) != count ||
         history[count-1].time != closed_time)
         return false;
      if(reseed) m_reel.Reset();
      for(int i=0;i<count;i++)
         m_reel.Update(history[i].high,history[i].low,history[i].close);
      m_indicator_time=closed_time;
      return m_reel.Ready();
   }

   bool ReadEntryInputs(MqlRates &closed, double &upper, double &lower,
                        double &adx, double &adx_prev, double &atr)
   {
      int count = m_cfg.TrendLookback + 1;
      MqlRates rates[];
      ArraySetAsSeries(rates, true);
      if(CopyRates(m_cfg.Symbol, m_cfg.Timeframe, 1, count, rates) != count)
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
      if(m_cfg.Profile!=PHASE8H_TREND)
      {
         if(!UpdateReelIndicators(closed.time)) return false;
         atr=m_reel.atr;
         adx=m_reel.adx;
         return true;
      }
      double adx_values[];
      ArraySetAsSeries(adx_values, true);
      double atr_value[1];
      if(CopyBuffer(m_handle_adx, 0, 1, 2, adx_values) != 2 ||
         CopyBuffer(m_handle_atr, 0, 1, 1, atr_value) != 1)
         return false;

      adx = adx_values[0];
      adx_prev = adx_values[1];
      atr = atr_value[0];
      return MathIsValidNumber(adx) && MathIsValidNumber(adx_prev) &&
             MathIsValidNumber(atr) && adx != EMPTY_VALUE &&
             adx_prev != EMPTY_VALUE && atr != EMPTY_VALUE && atr > 0;
   }

   void OpenPosition(const int direction, const double signal_price,
                     const double boundary=0, const int grid_level=-1)
   {
      long ticket = m_next_ticket++;
      double quote = direction > 0 ? m_tick.ask : m_tick.bid;
      bool grid = grid_level >= 0;
      bool reel = m_cfg.Profile != PHASE8H_TREND;
      string cause = "breakout_close";
      if(reel) cause = grid ? StringFormat("grid_level_%d",grid_level+1) : (direction>0 ? "BO_L" : "BO_S");
      double level_price = reel && !grid ? PriceToTick(boundary) : signal_price;
      Log(EVT_SIGNAL, cause, ticket, direction, level_price);
      if(m_day_blocked || m_mdd_halted || m_log_failed || ArraySize(m_positions) >= m_cfg.MaxPositions)
      {
         Log(EVT_RISK_BLOCK, "entry_blocked", ticket, direction);
         return;
      }

      double entry = FillPrice(quote, direction);
      double stop=0, target=0, requested=0;
      if(reel)
      {
         if(!grid)
         {
            double anchor=PriceToTick(boundary);
            stop=PriceToTick(anchor-direction*0.8*m_atr);
            target=PriceToTick(anchor+direction*m_atr);
            // A next-tick market fill outside the bracket has no defined video execution.
            if(stop<=0 || direction*(ExitQuote(direction)-stop)<=0 ||
               direction*(target-entry)<=0)
            {
               Log(EVT_RISK_BLOCK,"reel_gap_outside_bracket",ticket,direction);
               return;
            }
         }
         double base=m_cfg.BaseLot;
         if(m_cfg.AutoLot)
            base*=m_balance/(m_cfg.ReferenceBalance>0 ? m_cfg.ReferenceBalance : 50000.0);
         requested=MathMax(m_lot_min,base)*ReelLotMultiplier(grid ? grid_level : 0);
         requested=MathRound(requested/m_lot_step)*m_lot_step;
      }
      else
      {
         stop=PriceToTick(entry-direction*m_atr*m_cfg.TrendAtrStopMult);
         double loss_at_stop=0;
         if(stop<=0 || direction*(entry-stop)<=0 ||
            !OrderCalcProfit(Side(direction),m_cfg.Symbol,1.0,entry,FillPrice(stop,-direction),loss_at_stop) ||
            loss_at_stop>=0)
         {
            Log(EVT_ERROR,"stop_profit_calculation_failed",ticket,direction);
            return;
         }
         double sizing_equity=m_cfg.Compounding ? m_equity : m_cfg.InitialBalance;
         double risk_cash=MathMin(sizing_equity,m_equity)*m_cfg.RiskPerTradePct/100.0;
         requested=risk_cash/(-loss_at_stop+m_cfg.CommissionPerLot);
      }
      double capacity = m_lot_max;
      if(m_lot_limit > 0)
      {
         double open_lots = 0;
         for(int i = 0; i < ArraySize(m_positions); i++)
            if(m_positions[i].Direction == direction)
               open_lots += m_positions[i].Volume;
         capacity = MathMin(capacity, MathMax(0, m_lot_limit - open_lots));
      }
      double lots = LotFloor(MathMin(capacity, requested));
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
      pos.Grid = grid;
      pos.Ticket = ticket;
      pos.Direction = direction;
      pos.Volume = lots;
      pos.EntryPrice = entry;
      pos.StopLoss = stop;
      pos.Tp1Price = reel ? target : PriceToTick(entry + direction * m_atr * m_cfg.TrendTp1RMult);
      pos.Tp2Price = reel ? 0 : PriceToTick(entry + direction * m_atr * m_cfg.TrendTp2RMult);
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

   bool ClosePosition(const int index, const double volume, const string reason, const double basket_target=0)
   {
      SPosition pos = m_positions[index];
      double quote = ExitQuote(pos.Direction);
      double fill = ExitFill(pos.Direction);
      if(reason=="BO_TP")
         fill=pos.Direction>0 ? MathMax(pos.Tp1Price,fill) : MathMin(pos.Tp1Price,fill);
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
      double target = (reason == "TP1" || reason == "BO_TP") ? pos.Tp1Price : (reason == "TP2" ? pos.Tp2Price : basket_target);
      Log(EVT_EXIT, reason, pos.Ticket, pos.Direction, fill, volume, pos.StopLoss,
          target, gross, swap, commission, quote);
      return true;
   }

   void GridStats(const int direction, SReelBasket &basket)
   {
      ZeroMemory(basket);
      for(int i = 0; i < ArraySize(m_positions); i++)
      {
         SPosition pos = m_positions[i];
         if(pos.Grid && pos.Direction == direction)
            basket.Add(pos.EntryPrice, pos.Volume);
      }
   }

   void ManageBasket(const int direction, double &exit_target)
   {
      SReelBasket basket;
      GridStats(direction, basket);
      if(basket.count == 0)
      {
         exit_target = 0;
         return;
      }
      if(exit_target == 0)
      {
         double target = basket.Target(direction, m_cfg.BasketDistance);
         if(direction * (ExitQuote(direction) - target) < 0) return;
         exit_target = target;
         Log(EVT_REEL_STATE, "basket_trigger", 0, direction, basket.mean, basket.lots, 0, target);
      }
      // Latch the original decision across failed exits, even if the remaining mean changes.
      bool pending = false;
      for(int i = ArraySize(m_positions)-1; i >= 0; i--)
      {
         if(m_positions[i].Grid && m_positions[i].Direction == direction &&
            !ClosePosition(i, m_positions[i].Volume, "BASKET_TARGET", exit_target))
            pending = true;
      }
      if(!pending) exit_target = 0;
   }

   bool ReelSessionOpen()
   {
      if(!m_cfg.UseSession) return true;
      // Subtract the opening hour so the post-midnight interval belongs to the opening day.
      MqlDateTime session;
      TimeToStruct(m_tick.time+(540-m_cfg.ServerUtcMinutes)*60-9*3600,session);
      return session.day_of_week>=1 && session.day_of_week<=5 &&
             session.hour<m_cfg.SessionEnd-9;
   }

   void ReelEntry(const MqlRates &bar,const double upper,const double lower)
   {
      int direction=m_reel.Breakout(bar.high,bar.low,bar.close,upper,lower,m_cfg.UseWicks);
      if(direction!=0)
      {
         if(ReelSessionOpen())
         {
            switch(m_cfg.ReelEntryPolicy)
            {
               case REEL_ENTRY_NEXT_BAR_MARKET:
                  OpenPosition(direction,bar.close,direction>0 ? upper : lower);
                  break;
               case REEL_ENTRY_TOUCH_LIMIT:
                  // Queue boundary touch limit order for execution on subsequent ticks
                  QueueTouchLimitOrder(direction, direction>0 ? upper : lower, upper, lower);
                  break;
               case REEL_ENTRY_INTRABAR_BREAK:
                  // Intrabar breakout - handled on tick in OnTick
                  Log(EVT_SIGNAL, "reel_intrabar_queued", 0, direction, direction>0 ? upper : lower);
                  break;
            }
         }
         return;
      }
      if(m_cfg.Profile!=REEL_GRID_REPLAY) return;
      int touch=0;
      if(m_center>0)
         touch=ReelGridTouch(bar.high,bar.low,PriceToTick(m_center+m_spacing),PriceToTick(m_center-m_spacing));
      if(m_center>0 && touch==0) return;
      double previous_spacing=m_spacing;
      m_center=PriceToTick(bar.close);
      m_spacing=MathMax(m_cfg.GridATR*m_atr,2*m_tick_size);
      Log(EVT_REEL_STATE,StringFormat("grid_center spacing=%g",m_spacing),0,touch,m_center);
      if(touch==0 || !ReelSessionOpen() || (touch>0 ? m_exit_long : m_exit_short)!=0) return;
      SReelBasket basket;
      GridStats(touch,basket);
      int level=basket.count;
      double entry=FillPrice(touch>0 ? m_tick.ask : m_tick.bid,touch);
      if(level<m_cfg.Layers && (level==0 || touch*(basket.last-entry)>=previous_spacing))
         OpenPosition(touch,bar.close,0,level);
   }

   void QueueTouchLimitOrder(const int direction, const double limit_price,
                              const double upper_boundary, const double lower_boundary)
   {
      if(m_day_blocked || m_mdd_halted || m_log_failed || ArraySize(m_positions) >= m_cfg.MaxPositions)
      {
         Log(EVT_RISK_BLOCK, "entry_blocked", 0, direction);
         return;
      }
      SPendingLimitOrder order;
      order.Ticket = m_next_ticket++;
      order.Direction = direction;
      order.LimitPrice = PriceToTick(limit_price);
      order.SignalBarIndex = m_bar_index;
      order.ExpiryBarIndex = m_bar_index + m_cfg.ReelLimitExpiryBars;
      order.UpperBoundary = upper_boundary;
      order.LowerBoundary = lower_boundary;
      int index = ArraySize(m_pending_limits);
      if(ArrayResize(m_pending_limits, index + 1) != index + 1)
      {
         Log(EVT_ERROR, "pending_limit_allocation_failed", order.Ticket, direction);
         return;
      }
      m_pending_limits[index] = order;
      Log(EVT_SIGNAL, "reel_touch_limit_queued", order.Ticket, direction, limit_price);
   }

   void ProcessPendingLimits()
   {
      for(int i = ArraySize(m_pending_limits) - 1; i >= 0; i--)
      {
         SPendingLimitOrder order = m_pending_limits[i];
         // Check expiry
         if(m_bar_index >= order.ExpiryBarIndex)
         {
            Log(EVT_SIGNAL, "reel_touch_limit_expired", order.Ticket, order.Direction);
            ArrayRemove(m_pending_limits, i, 1);
            continue;
         }
         // Check if price touched the limit
         bool triggered = false;
         if(order.Direction > 0)
         {
            // Long: Ask <= LimitPrice (price came down to our buy limit)
            if(m_tick.ask <= order.LimitPrice + m_tick_size) triggered = true;
         }
         else
         {
            // Short: Bid >= LimitPrice (price went up to our sell limit)
            if(m_tick.bid >= order.LimitPrice - m_tick_size) triggered = true;
         }
         if(triggered)
         {
            // Execute the limit order
            double entry_price = FillPrice(order.LimitPrice, order.Direction);
            double stop_price, target_price;
            // Use the limit price (touched boundary) as anchor for bracket calculation
            double anchor = order.LimitPrice;
            stop_price = PriceToTick(anchor - order.Direction * 0.8 * m_atr);
            target_price = PriceToTick(anchor + order.Direction * m_atr);
            
            // Validate bracket
            if(stop_price <= 0 || order.Direction * (ExitQuote(order.Direction) - stop_price) <= 0 ||
               order.Direction * (target_price - entry_price) <= 0)
            {
               Log(EVT_RISK_BLOCK, "reel_gap_outside_bracket", order.Ticket, order.Direction);
               ArrayRemove(m_pending_limits, i, 1);
               continue;
            }
            
            // Calculate volume (same as ReelEntry grid logic)
            double base = m_cfg.BaseLot;
            if(m_cfg.AutoLot)
               base *= m_balance / (m_cfg.ReferenceBalance > 0 ? m_cfg.ReferenceBalance : 50000.0);
            double requested = MathMax(m_lot_min, base) * ReelLotMultiplier(0);
            requested = MathRound(requested / m_lot_step) * m_lot_step;
            
            // Check capacity
            double capacity = m_lot_max;
            if(m_lot_limit > 0)
            {
               double open_lots = 0;
               for(int j = 0; j < ArraySize(m_positions); j++)
                  if(m_positions[j].Direction == order.Direction)
                     open_lots += m_positions[j].Volume;
               capacity = MathMin(capacity, MathMax(0, m_lot_limit - open_lots));
            }
            double lots = LotFloor(MathMin(capacity, requested));
            if(lots < m_lot_min)
            {
               Log(EVT_RISK_BLOCK, "below_minimum_volume", order.Ticket, order.Direction);
               ArrayRemove(m_pending_limits, i, 1);
               continue;
            }
            
            // Check margin
            double margin = 0;
            if(!OrderCalcMargin(Side(order.Direction), m_cfg.Symbol, lots, entry_price, margin) || margin <= 0)
            {
               Log(EVT_ERROR, "margin_calculation_failed", order.Ticket, order.Direction);
               ArrayRemove(m_pending_limits, i, 1);
               continue;
            }
            margin *= MathMax(1.0, (double)m_account_leverage / m_cfg.Leverage);
            double commission = lots * m_cfg.CommissionPerLot;
            if(margin + commission > (m_equity - m_margin) * 0.9)
            {
               Log(EVT_RISK_BLOCK, "insufficient_virtual_margin", order.Ticket, order.Direction);
               ArrayRemove(m_pending_limits, i, 1);
               continue;
            }
            
            // Create position
            SPosition pos;
            pos.Grid = false;
            pos.Ticket = order.Ticket;
            pos.Direction = order.Direction;
            pos.Volume = lots;
            pos.EntryPrice = entry_price;
            pos.StopLoss = stop_price;
            pos.Tp1Price = target_price;
            pos.Tp2Price = 0;
            pos.EntryBarIndex = m_bar_index;
            pos.ExtremePrice = ExitQuote(order.Direction);
            pos.Tp1Taken = false;
            pos.SwapAccum = 0;
            pos.CommissionRemaining = commission;
            pos.MarginRemaining = margin;
            
            int pidx = ArraySize(m_positions);
            if(ArrayResize(m_positions, pidx + 1) != pidx + 1)
            {
               Log(EVT_ERROR, "position_allocation_failed", order.Ticket, order.Direction);
               ArrayRemove(m_pending_limits, i, 1);
               continue;
            }
            m_positions[pidx] = pos;
            m_balance -= commission;
            m_equity -= commission;
            m_margin += margin;
            MarkEquity();
            Log(EVT_FILL, "simulated_entry_touch_limit", order.Ticket, order.Direction, entry_price, lots, stop_price, target_price, 0, 0, commission, order.LimitPrice);
            
            ArrayRemove(m_pending_limits, i, 1);
         }
      }
   }

   void ManagePositions()
   {
      if(m_cfg.Profile==REEL_GRID_REPLAY)
      {
         ManageBasket(1,m_exit_long);
         ManageBasket(-1,m_exit_short);
      }
      for(int i = ArraySize(m_positions) - 1; i >= 0; i--)
      {
         SPosition pos = m_positions[i];
         if(pos.Grid) continue;
         int direction = pos.Direction;
         double quote = ExitQuote(direction);
         if(direction * (quote - pos.StopLoss) <= 0)
         {
            ClosePosition(i, pos.Volume, "STOP");
            continue;
         }
         if(m_cfg.Profile!=PHASE8H_TREND)
         {
            if(direction*(quote-pos.Tp1Price)>=0) ClosePosition(i,pos.Volume,"BO_TP");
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
      m_indicator_time=0;
      m_center=0; m_spacing=0;
      m_exit_long=0; m_exit_short=0;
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
      if((m_cfg.Profile!=PHASE8H_TREND &&
         (m_cfg.BaseLot<=0 ||
          (m_cfg.Profile==REEL_GRID_REPLAY && (m_cfg.Layers<1 || m_cfg.Layers>14 ||
           m_cfg.GridATR<=0 || m_cfg.BasketDistance<=0)) ||
          (m_cfg.UseSession && ((m_cfg.SessionEnd!=23 && m_cfg.SessionEnd!=25) ||
           MathAbs(m_cfg.ServerUtcMinutes)>14*60)))) ||
         (m_cfg.ReelEntryPolicy < REEL_ENTRY_NEXT_BAR_MARKET || m_cfg.ReelEntryPolicy > REEL_ENTRY_INTRABAR_BREAK) ||
         (m_cfg.ReelLimitExpiryBars < 1 || m_cfg.ReelLimitExpiryBars > 10))
         return false;
      if(m_cfg.Profile==REEL_GRID_REPLAY && !MQLInfoInteger(MQL_TESTER))
      {
         Print("Reel basket reconstruction requires Strategy Tester.");
         return false;
      }
      if(!m_cfg.DryRun || m_cfg.Symbol != _Symbol || m_cfg.Timeframe != _Period ||
         m_cfg.InitialBalance <= 0 ||
         m_cfg.MaxDailyLossPct <= 0 || m_cfg.MaxDailyLossPct > 100 ||
         m_cfg.MaxEquityDrawdownPct <= 0 || m_cfg.MaxEquityDrawdownPct > 100 ||
         m_cfg.MaxPositions <= 0 || m_cfg.Leverage <= 0 ||
         m_cfg.TrendLookback < 1 ||
         (m_cfg.Profile==PHASE8H_TREND && (m_cfg.RiskPerTradePct <= 0 || m_cfg.RiskPerTradePct > 100 ||
         m_cfg.AdxPeriod <= 0 || m_cfg.AtrMin < 0 || m_cfg.AtrMax < m_cfg.AtrMin ||
         m_cfg.TrendAtrStopMult <= 0 ||
         m_cfg.TrendTrailingMult <= 0 || m_cfg.TrendTp1RMult <= 0 ||
         m_cfg.TrendTp2RMult <= m_cfg.TrendTp1RMult ||
         m_cfg.TrendTp1Ratio <= 0 || m_cfg.TrendTp1Ratio >= 1 || m_cfg.TrendMaxHoldBars <= 0)) ||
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

      if(m_cfg.Profile==PHASE8H_TREND)
      {
         m_handle_adx = iADX(m_cfg.Symbol, m_cfg.Timeframe, m_cfg.AdxPeriod);
         m_handle_atr = iATR(m_cfg.Symbol, m_cfg.Timeframe, 14);
         if(m_handle_adx == INVALID_HANDLE || m_handle_atr == INVALID_HANDLE)
         {
            Print("Indicator initialization failed: ", GetLastError());
            return false;
         }
      }
      string profile=m_cfg.Profile==PHASE8H_TREND ? "phase8h_relaxed_trend" : EnumToString(m_cfg.Profile);
      m_ready = m_logger.Init(m_cfg.Symbol,m_cfg.Magic,profile);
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
         if(m_cfg.Profile!=PHASE8H_TREND)
            inputs=StringFormat("tf=%s N=%d wick=%d ema=20/50 adx=14/14/20 atr=14 sl=0.8 tp=1 grid_k=%g layers=%d basket=%g base_lot=%g auto_lot=%d ref_balance=%g session=%d end_jst=%d server_utc_min=%d cap=%d day_loss=%g mdd=%g",
                       EnumToString(m_cfg.Timeframe),m_cfg.TrendLookback,(int)m_cfg.UseWicks,m_cfg.GridATR,
                       m_cfg.Layers,m_cfg.BasketDistance,m_cfg.BaseLot,(int)m_cfg.AutoLot,m_cfg.ReferenceBalance,
                       (int)m_cfg.UseSession,m_cfg.SessionEnd,m_cfg.ServerUtcMinutes,m_cfg.MaxPositions,
                       m_cfg.MaxDailyLossPct,m_cfg.MaxEquityDrawdownPct);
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
         if(!entry_data)
         {
            if(ArraySize(m_positions) > 0) Log(EVT_ERROR, "closed_bar_indicators_unavailable");
            else if(m_cfg.Profile != PHASE8H_TREND) Log(EVT_REEL_STATE, "waiting_for_closed_history");
         }
      }
      if(entry_data)
         m_atr = atr;

      // Manage active positions on each tick, even if entry data or risk limits block trading.
      ManagePositions();
      if(m_cfg.Profile != PHASE8H_TREND)
         ProcessPendingLimits();
      bool marked = MarkEquity();
      if(new_bar && marked)
         Log(EVT_DAILY, "bar_snapshot");
      if(!entry_data || !marked) return;
      if(m_cfg.Profile!=PHASE8H_TREND)
      {
         ReelEntry(closed,upper,lower);
         return;
      }
      if(atr < m_cfg.AtrMin || atr > m_cfg.AtrMax ||
         adx < m_cfg.AdxThreshold || adx_prev < m_cfg.AdxPersistence)
         return;

      int direction = closed.close > upper ? 1 : (closed.close < lower ? -1 : 0);
      if(direction != 0)
         OpenPosition(direction, closed.close);
   }
};

#endif
