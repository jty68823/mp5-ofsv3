//+------------------------------------------------------------------+
//| Engine.mqh — Paper Trading Engine (Phase 9)                      |
//| Phase 8g G2 복합 레짐 로직을 MQL5로 이식, DRY_RUN 모드            |
//| 실시간 신호 생성 → 시뮬 체결 → 로깅 → 위험 관리                   |
//+------------------------------------------------------------------+
#property copyright "OFSV3 Research"
#property link      "https://github.com/"
#property version   "1.00"
#property strict

#include "Logger.mqh"

//--- 설정 구조체 (Phase 8g G2 파라미터 고정)
struct SConfig
{
   //--- 공통
   string         Symbol;              // 심볼 (GOLD)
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

   //--- ADX 레짐 분류
   int            AdxPeriod;           // 14
   double         AdxThreshold;        // 25.0

   //--- 추세 레짐 (ADX >= 25)
   int            TrendLookback;       // 20 (브레이크아웃)
   double         TrendAtrStopMult;    // 3.0
   double         TrendTrailingMult;   // 1.8
   double         TrendTpRMult;        // 1.8 (R-배수)
   double         TrendTpRatio;        // 0.4 (40% 부분익절)
   int            TrendMaxHoldBars;    // 150

   //--- 횡보 레짐 (ADX < 25)
   int            RangeBbPeriod;       // 20
   double         RangeBbMult;         // 2.0
   int            RangeRsiPeriod;      // 14
   double         RangeRsiOversold;    // 25.0
   double         RangeRsiOverbought;  // 75.0
   double         RangeBbWidthMinPct;  // 0.005 (0.5%)
   double         RangeAdxMax;         // 20.0
   double         RangeAtrStopMult;    // 1.2
   int            RangeMaxHoldBars;    // 36

   //--- 비용 모델 (백테스트와 동일 가정)
   double         SpreadPoints;        // 스프레드 포인트 (실시간 측정)
   double         SlippagePoints;      // 슬리피지 포인트 (백테스트: adverse 1.5p)
   double         CommissionPerLot;    // 수수료 $/lot (백테스트: 0 가정)
   int            SwapTripleWeekday;   // 수요일=2 (0=일, 2=수)
};

//--- 포지션 상태 (시뮬용)
struct SPosition
{
   long           Ticket;              // 가상 티켓
   int            Direction;           // +1=BUY, -1=SELL
   double         Volume;              // 랏
   double         EntryPrice;          // 진입가
   double         StopLoss;            // 손절가
   datetime       EntryTime;           // 진입 시각 (datetime)
   int            EntryBarIndex;       // 진입 봉 인덱스
   double         HighestPrice;        // 진입 후 최고가 (트레일링용)
   double         LowestPrice;         // 진입 후 최저가 (트레일링용)
   bool           PartialTaken;        // 부분익절 여부
   double         RealizedPnl;         // 실현 손익 누적
   double         SwapAccum;           // 스왑 누적
   double         CommissionPaid;      // 수수료 누적
   string         Regime;              // "TREND" or "RANGE"
   string         Tag;                 // 진입 태그
};

//--- 엔진 클래스
class CEngine
{
private:
   SConfig        m_cfg;
   CLogger       *m_logger;            // 포인터로 변경 (동적 생성)
   SPosition      m_positions[];       // 시뮬 포지션 배열
   int            m_max_positions;     // 최대 포지션 수
   long           m_next_ticket;       // 다음 티켓 번호

   //--- 지표 핸들
   int            m_handle_adx;
   int            m_handle_atr;
   int            m_handle_bb;
   int            m_handle_rsi;

   //--- 데이터 버퍼
   double         m_adx_buf[];
   double         m_atr_buf[];
   double         m_bb_upper[];
   double         m_bb_lower[];
   double         m_bb_middle[];
   double         m_rsi_buf[];

   //--- 상태 변수
   datetime       m_last_bar_time;     // 마지막 처리 봉 시간
   int            m_bars_processed;    // 처리된 봉 수
   double         m_daily_pnl;         // 일일 손익
   datetime       m_last_day;          // 마지막 일자
   double         m_day_start_equity;  // 일일 시작 에쿼티
   bool           m_day_blocked;       // 일일 손실 한도 차단 여부
   bool           m_mdd_halted;        // MDD 정지 여부
   double         m_peak_equity;       // 피크 에쿼티
   int            m_signals_generated; // 생성된 신호 수
   int            m_orders_sent;       // 전송된 주문 수 (시뮬)
   int            m_fills;             // 체결 수 (시뮬)

public:
   //--- 생성자
   void CEngine(const SConfig &cfg)
   {
      m_cfg = cfg;
      m_logger = new CLogger("paper_" + cfg.Symbol, LOG_INFO, true);
      m_max_positions = cfg.MaxPositions;
      m_next_ticket = 1000000;
      m_last_bar_time = 0;
      m_bars_processed = 0;
      m_daily_pnl = 0.0;
      m_last_day = 0;
      m_day_start_equity = cfg.InitialBalance;
      m_day_blocked = false;
      m_mdd_halted = false;
      m_peak_equity = cfg.InitialBalance;
      m_signals_generated = 0;
      m_orders_sent = 0;
      m_fills = 0;

      ArrayResize(m_positions, 0);
   }

   //--- 소멸자
   void ~CEngine()
   {
      if(m_logger != NULL)
      {
         m_logger.Info("Engine shutdown", StringFormat("bars=%d signals=%d orders=%d fills=%d",
                     m_bars_processed, m_signals_generated, m_orders_sent, m_fills));
         delete m_logger;
         m_logger = NULL;
      }
   }

   //--- 초기화 (지표 생성)
   bool Init()
   {
      // ADX
      m_handle_adx = iADX(m_cfg.Symbol, m_cfg.Timeframe, m_cfg.AdxPeriod);
      if(m_handle_adx == INVALID_HANDLE)
      {
         if(m_logger != NULL) m_logger.Error("Failed to create ADX handle", GetLastError());
         return false;
      }

      // ATR
      m_handle_atr = iATR(m_cfg.Symbol, m_cfg.Timeframe, 14);
      if(m_handle_atr == INVALID_HANDLE)
      {
         if(m_logger != NULL) m_logger.Error("Failed to create ATR handle", GetLastError());
         return false;
      }

      // Bollinger Bands
      m_handle_bb = iBands(m_cfg.Symbol, m_cfg.Timeframe, m_cfg.RangeBbPeriod, 0, m_cfg.RangeBbMult, PRICE_CLOSE);
      if(m_handle_bb == INVALID_HANDLE)
      {
         if(m_logger != NULL) m_logger.Error("Failed to create BB handle", GetLastError());
         return false;
      }

      // RSI
      m_handle_rsi = iRSI(m_cfg.Symbol, m_cfg.Timeframe, m_cfg.RangeRsiPeriod, PRICE_CLOSE);
      if(m_handle_rsi == INVALID_HANDLE)
      {
         if(m_logger != NULL) m_logger.Error("Failed to create RSI handle", GetLastError());
         return false;
      }

      if(m_logger != NULL)
         m_logger.Info("Indicators initialized", StringFormat("ADX=%d ATR=%d BB=%d RSI=%d",
                     m_handle_adx, m_handle_atr, m_handle_bb, m_handle_rsi));
      return true;
   }

   //--- 메인 루프 (OnTick에서 호출)
   void OnTick()
   {
      // 1. 새 봉 확인
      datetime cur_bar_time = iTime(m_cfg.Symbol, m_cfg.Timeframe, 0);
      if(cur_bar_time == m_last_bar_time) return; // 같은 봉이면 스킵

      // 2. 일자 변경 체크
      CheckDayChange(cur_bar_time);

      // 3. 지표 데이터 업데이트
      if(!UpdateIndicators()) return;

      // 4. 기존 포지션 관리 (스탑/TP/트레일/최대보유/강제청산)
      ManagePositions(cur_bar_time);

      // 5. 신규 진입 신호 생성 (MDD 정지/일일 차단 시 스킵)
      if(!m_mdd_halted && !m_day_blocked)
      {
         CheckEntrySignals(cur_bar_time);
      }

      // 6. 계좌 스냅샷 로그 (일일 1회 또는 포지션 변경 시)
      if(m_bars_processed % 96 == 0 || m_fills > 0) // 96봉 = 1일(M15)
      {
         if(m_logger != NULL) m_logger.LogAccountSnapshot(m_cfg.Symbol, m_cfg.Magic);
      }

      m_last_bar_time = cur_bar_time;
      m_bars_processed++;
   }

   //--- 일자 변경 체크 및 스왑 적용
   void CheckDayChange(const datetime cur_time)
   {
      // TimeDayOfYear 대신 수동 계산
      int cur_day = DayOfYear(cur_time);
      int last_day = (m_last_day != 0) ? DayOfYear(m_last_day) : -1;

      if(m_last_day != 0 && cur_day != last_day)
      {
         // 일일 리셋
         m_daily_pnl = 0.0;
         m_day_blocked = false;
         m_day_start_equity = AccountInfoDouble(ACCOUNT_EQUITY);

         // 수요일 스왑 3배 (서버 시간 기준) - MqlDateTime.day_of_week 사용 (0=일, 2=수)
         MqlDateTime dt_struct;
         TimeToStruct(cur_time, dt_struct);
         if(dt_struct.day_of_week == m_cfg.SwapTripleWeekday)
         {
            ApplySwapTriple();
         }

         if(m_logger != NULL)
            m_logger.Info("New trading day", StringFormat("day=%d equity=%.2f", cur_day, m_day_start_equity));
      }
      m_last_day = cur_time;
   }

   //--- 헬퍼: 연중 일자 계산 (1~366)
   int DayOfYear(const datetime dt)
   {
      MqlDateTime dt_struct;
      TimeToStruct(dt, dt_struct);
      // 1월 1일부터의 경과 일수 계산
      int days_in_month[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
      // 윤년 체크
      if((dt_struct.year % 4 == 0 && dt_struct.year % 100 != 0) || (dt_struct.year % 400 == 0))
         days_in_month[1] = 29;

      int day_of_year = dt_struct.day;
      for(int m = 0; m < dt_struct.mon - 1; m++)
         day_of_year += days_in_month[m];
      return day_of_year;
   }

   //--- 지표 버퍼 업데이트
   bool UpdateIndicators()
   {
      int need = MathMax(m_cfg.AdxPeriod, MathMax(14, MathMax(m_cfg.RangeBbPeriod, m_cfg.RangeRsiPeriod))) + 10;
      int total = iBars(m_cfg.Symbol, m_cfg.Timeframe);
      if(total < need)
      {
         if(m_logger != NULL) m_logger.Warn("Insufficient bars", StringFormat("have=%d need=%d", total, need));
         return false;
      }

      ArrayResize(m_adx_buf, need);
      ArrayResize(m_atr_buf, need);
      ArrayResize(m_bb_upper, need);
      ArrayResize(m_bb_lower, need);
      ArrayResize(m_bb_middle, need);
      ArrayResize(m_rsi_buf, need);

      // 최신 need개 봉 데이터 가져오기 (0=현재 형성중, 1=최근 확정)
      if(CopyBuffer(m_handle_adx, 0, 1, need, m_adx_buf) != need) return false;
      if(CopyBuffer(m_handle_atr, 0, 1, need, m_atr_buf) != need) return false;
      if(CopyBuffer(m_handle_bb, 0, 1, need, m_bb_upper) != need) return false;    // 상단
      if(CopyBuffer(m_handle_bb, 1, 1, need, m_bb_middle) != need) return false;   // 중간
      if(CopyBuffer(m_handle_bb, 2, 1, need, m_bb_lower) != need) return false;    // 하단
      if(CopyBuffer(m_handle_rsi, 0, 1, need, m_rsi_buf) != need) return false;

      return true;
   }

   //--- 신규 진입 신호 체크 (Phase 8g G2 로직)
   void CheckEntrySignals(const datetime cur_time)
   {
      // 현재 봉 인덱스 1 (최근 확정 봉)
      int i = 0; // m_adx_buf[0]이 최근 확정 봉

      double adx = m_adx_buf[i];
      double atr = m_atr_buf[i];
      double close = iClose(m_cfg.Symbol, m_cfg.Timeframe, 1);
      double high = iHigh(m_cfg.Symbol, m_cfg.Timeframe, 1);
      double low = iLow(m_cfg.Symbol, m_cfg.Timeframe, 1);

      if(adx <= 0 || atr <= 0) return;

      bool is_trend = (adx >= m_cfg.AdxThreshold);

      //--- 추세 레짐: 브레이크아웃 20봉
      if(is_trend)
      {
         double brk_hi = HighestHigh(m_cfg.TrendLookback);
         double brk_lo = LowestLow(m_cfg.TrendLookback);

         int sig = 0;
         if(close > brk_hi) sig = 1;
         else if(close < brk_lo) sig = -1;

         if(sig != 0)
         {
            OpenPosition(sig, close, atr, "TREND", StringFormat("bo%d", m_cfg.TrendLookback), cur_time);
         }
      }
      //--- 횡보 레짐: BB + RSI 평균회귀
      else
      {
         // Phase 8g 필터: ADX <= 20 (강한 횡보만)
         if(adx > m_cfg.RangeAdxMax) return;

         double bb_upper = m_bb_upper[i];
         double bb_lower = m_bb_lower[i];
         double bb_mid = m_bb_middle[i];
         double rsi = m_rsi_buf[i];

         // BB 폭 필터: (Upper - Lower) / close >= 0.5%
         double bb_width = (bb_upper - bb_lower) / close;
         if(bb_width < m_cfg.RangeBbWidthMinPct) return;

         int sig = 0;
         if(close <= bb_lower && rsi <= m_cfg.RangeRsiOversold) sig = 1;
         else if(close >= bb_upper && rsi >= m_cfg.RangeRsiOverbought) sig = -1;

         if(sig != 0)
         {
            OpenPosition(sig, close, atr, "RANGE", StringFormat("bb_rsi%d", m_cfg.RangeBbPeriod), cur_time);
         }
      }
   }

   //--- 포지션 진입 (시뮬)
   void OpenPosition(int dir, double entry_price, double atr, const string regime, const string tag, datetime entry_time)
   {
      // 포지션 수 제한
      if(ArraySize(m_positions) >= m_max_positions) return;

      // 랏 사이징 (고정분율 0.25% 복리)
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      double risk_cash = equity * (m_cfg.RiskPerTradePct / 100.0);
      double stop_dist = atr * (regime == "TREND" ? m_cfg.TrendAtrStopMult : m_cfg.RangeAtrStopMult);
      double stop_price = entry_price - dir * stop_dist;
      double loss_per_lot = stop_dist * GetTickValue(); // 포인트당 가치

      if(loss_per_lot <= 0) return;

      double lots = risk_cash / loss_per_lot;
      // 스텝 반올림
      lots = NormalizeDouble(MathFloor(lots / m_cfg.VolumeStep) * m_cfg.VolumeStep, 2);
      lots = MathMax(m_cfg.VolumeMin, MathMin(lots, m_cfg.VolumeMax));

      // 마진 체크
      double margin_req = GetMarginRequired(lots, entry_price);
      double free_margin = AccountInfoDouble(ACCOUNT_MARGIN_FREE); // deprecated 수정
      if(margin_req > free_margin * 0.9) // 90% 안전 마진
      {
         if(m_logger != NULL)
            m_logger.LogEvent(EVT_RISK_BLOCK, m_cfg.Symbol, m_cfg.Magic, 0, dir, entry_price, lots,
                           stop_price, 0, 0, 0, 0, equity, AccountInfoDouble(ACCOUNT_BALANCE),
                           AccountInfoDouble(ACCOUNT_MARGIN), free_margin, "margin_insufficient");
         return;
      }

      // 수수료 차감 (시뮬)
      double commission = lots * m_cfg.CommissionPerLot;
      double slippage_cost = lots * m_cfg.SlippagePoints * GetTickValue();

      // 가상 포지션 생성
      SPosition pos;
      pos.Ticket = m_next_ticket++;
      pos.Direction = dir;
      pos.Volume = lots;
      pos.EntryPrice = entry_price;
      pos.StopLoss = stop_price;
      pos.EntryTime = entry_time;
      pos.EntryBarIndex = m_bars_processed;
      pos.HighestPrice = entry_price;
      pos.LowestPrice = entry_price;
      pos.PartialTaken = false;
      pos.RealizedPnl = -commission - slippage_cost; // 진입 비용 선반영
      pos.SwapAccum = 0;
      pos.CommissionPaid = commission;
      pos.Regime = regime;
      pos.Tag = tag;

      int idx = ArraySize(m_positions);
      ArrayResize(m_positions, idx + 1);
      m_positions[idx] = pos;

      m_orders_sent++;
      m_fills++;

      // 로그
      if(m_logger != NULL)
         m_logger.LogEvent(EVT_SIGNAL, m_cfg.Symbol, m_cfg.Magic, pos.Ticket, dir, entry_price, lots,
                        stop_price, 0, pos.RealizedPnl, 0, commission,
                        equity, AccountInfoDouble(ACCOUNT_BALANCE),
                        AccountInfoDouble(ACCOUNT_MARGIN), free_margin,
                        StringFormat("%s entry %s lots=%.2f atr=%.5f", regime, tag, lots, atr));
   }

   //--- 포지션 관리 (스탑/TP/트레일/최대보유/강제청산)
   void ManagePositions(const datetime cur_time)
   {
      double bid = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_ASK);
      double atr = m_atr_buf[0];

      for(int i = ArraySize(m_positions) - 1; i >= 0; i--)
      {
         SPosition pos = m_positions[i]; // 복사본 사용 (참조 대신)

         // 현재가 (방향별)
         double cur_price = (pos.Direction > 0) ? bid : ask;

         // 트레일링/최고최저가 업데이트
         if(pos.Direction > 0)
         {
            if(cur_price > pos.HighestPrice) pos.HighestPrice = cur_price;
         }
         else
         {
            if(cur_price < pos.LowestPrice) pos.LowestPrice = cur_price;
         }

         // 보유 봉 수
         int bars_held = m_bars_processed - pos.EntryBarIndex;
         int max_hold = (pos.Regime == "TREND") ? m_cfg.TrendMaxHoldBars : m_cfg.RangeMaxHoldBars;

         bool should_close = false;
         string close_reason = "";

         // 1. 스탑 체크 (갭 고려: 시가 갭시 시가 체결)
         double stop_price = pos.StopLoss;
         if(pos.Direction > 0)
         {
            // 롱: low <= stop이면 청산
            double low = iLow(m_cfg.Symbol, m_cfg.Timeframe, 1);
            if(low <= stop_price)
            {
               // 갭 다운 시 시가 체결
               double open = iOpen(m_cfg.Symbol, m_cfg.Timeframe, 1);
               double fill_price = (open < stop_price) ? open : stop_price;
               should_close = true;
               close_reason = "STOP";
               ClosePosition(i, fill_price, close_reason);
               continue;
            }
         }
         else
         {
            // 숏: high >= stop이면 청산
            double high = iHigh(m_cfg.Symbol, m_cfg.Timeframe, 1);
            if(high >= stop_price)
            {
               double open = iOpen(m_cfg.Symbol, m_cfg.Timeframe, 1);
               double fill_price = (open > stop_price) ? open : stop_price;
               should_close = true;
               close_reason = "STOP";
               ClosePosition(i, fill_price, close_reason);
               continue;
            }
         }

         // 2. 트레일링 (추세 레짐만)
         if(pos.Regime == "TREND" && !pos.PartialTaken)
         {
            double trail_dist = atr * m_cfg.TrendTrailingMult;
            double new_stop = 0;

            if(pos.Direction > 0)
            {
               new_stop = pos.HighestPrice - trail_dist;
               if(new_stop > pos.StopLoss)
               {
                  m_positions[i].StopLoss = new_stop; // 원본 배열 업데이트
                  if(m_logger != NULL)
                     m_logger.Debug("Trailing stop updated", StringFormat("ticket=%lld new_sl=%.5f", pos.Ticket, new_stop));
               }
            }
            else
            {
               new_stop = pos.LowestPrice + trail_dist;
               if(new_stop < pos.StopLoss)
               {
                  m_positions[i].StopLoss = new_stop; // 원본 배열 업데이트
                  if(m_logger != NULL)
                     m_logger.Debug("Trailing stop updated", StringFormat("ticket=%lld new_sl=%.5f", pos.Ticket, new_stop));
               }
            }
         }

         // 3. 부분익절 (추세 레짐만, R=1.8× 40%)
         if(pos.Regime == "TREND" && !pos.PartialTaken)
         {
            double entry_to_cur = (cur_price - pos.EntryPrice) * pos.Direction;
            double risk_per_lot = (pos.EntryPrice - pos.StopLoss) * pos.Direction;
            if(risk_per_lot > 0)
            {
               double r_multiple = entry_to_cur / risk_per_lot;
               if(r_multiple >= m_cfg.TrendTpRMult)
               {
                  // 부분 청산 40%
                  double partial_lots = NormalizeDouble(pos.Volume * m_cfg.TrendTpRatio, 2);
                  ClosePartialPosition(i, partial_lots, cur_price, "PARTIAL_TP");
                  m_positions[i].PartialTaken = true;
                  // 스탑을 진입가로 이동 (BE)
                  m_positions[i].StopLoss = pos.EntryPrice;
               }
            }
         }

         // 4. 최대 보유 봉 청산
         if(bars_held >= max_hold)
         {
            ClosePosition(i, cur_price, "MAX_HOLD");
            continue;
         }

         // 5. 강제 청산 조건 (MDD 정지 시 전체 청산은 안 함, 신규 진입만 차단 — 백테스트와 동일)
         // Phase 9에서는 MDD 정지 시에도 기존 포지션 유지 (백테스트 엔진과 일치)
      }
   }

   //--- 전체 청산
   void ClosePosition(int idx, double price, const string reason)
   {
      if(idx < 0 || idx >= ArraySize(m_positions)) return;

      SPosition pos = m_positions[idx];
      double pnl = (price - pos.EntryPrice) * pos.Direction * pos.Volume * GetTickValue();
      double net_pnl = pnl + pos.SwapAccum - pos.CommissionPaid;

      // 계좌 반영 (시뮬)
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      double balance = AccountInfoDouble(ACCOUNT_BALANCE);

      if(m_logger != NULL)
         m_logger.LogEvent(EVT_EXIT, m_cfg.Symbol, m_cfg.Magic, pos.Ticket, pos.Direction, price, pos.Volume,
                        pos.StopLoss, 0, net_pnl, pos.SwapAccum, pos.CommissionPaid,
                        equity, balance, AccountInfoDouble(ACCOUNT_MARGIN),
                        AccountInfoDouble(ACCOUNT_MARGIN_FREE),
                        StringFormat("%s close %s reason=%s r=%.2f", pos.Regime, pos.Tag, reason, net_pnl));

      // 배열에서 제거
      for(int j = idx; j < ArraySize(m_positions) - 1; j++)
      {
         m_positions[j] = m_positions[j + 1];
      }
      ArrayResize(m_positions, ArraySize(m_positions) - 1);
   }

   //--- 부분 청산
   void ClosePartialPosition(int idx, double lots, double price, const string reason)
   {
      if(idx < 0 || idx >= ArraySize(m_positions)) return;

      SPosition pos = m_positions[idx];
      if(lots >= pos.Volume) { ClosePosition(idx, price, reason); return; }

      double pnl = (price - pos.EntryPrice) * pos.Direction * lots * GetTickValue();
      double net_pnl = pnl; // 부분청산은 스왑/수수료 비례 배분 생략 (단순화)

      m_positions[idx].Volume -= lots;
      m_positions[idx].RealizedPnl += net_pnl;

      if(m_logger != NULL)
         m_logger.LogEvent(EVT_EXIT, m_cfg.Symbol, m_cfg.Magic, pos.Ticket, pos.Direction, price, lots,
                        pos.StopLoss, 0, net_pnl, 0, 0,
                        AccountInfoDouble(ACCOUNT_EQUITY), AccountInfoDouble(ACCOUNT_BALANCE),
                        AccountInfoDouble(ACCOUNT_MARGIN), AccountInfoDouble(ACCOUNT_MARGIN_FREE),
                        StringFormat("%s partial %s reason=%s lots=%.2f remain=%.2f", pos.Regime, pos.Tag, reason, lots, m_positions[idx].Volume));
   }

   //--- 스왑 3배 적용 (수요일)
   void ApplySwapTriple()
   {
      for(int i = 0; i < ArraySize(m_positions); i++)
      {
         SPosition pos = m_positions[i];
         double swap_per_lot = GetSwapPerLot(pos.Direction);
         double swap = swap_per_lot * pos.Volume * 3; // 3배
         m_positions[i].SwapAccum += swap;
         // 에쿼티 반영 (시뮬)
      }
      if(m_logger != NULL)
         m_logger.Info("Triple swap applied", StringFormat("positions=%d", ArraySize(m_positions)));
   }

   //--- 헬퍼: 최고가/최저가 (최근 N봉, 현재 봉 제외)
   double HighestHigh(int period)
   {
      double hh = -DBL_MAX;
      for(int i = 1; i <= period; i++)
      {
         double h = iHigh(m_cfg.Symbol, m_cfg.Timeframe, i);
         if(h > hh) hh = h;
      }
      return hh;
   }

   double LowestLow(int period)
   {
      double ll = DBL_MAX;
      for(int i = 1; i <= period; i++)
      {
         double l = iLow(m_cfg.Symbol, m_cfg.Timeframe, i);
         if(l < ll) ll = l;
      }
      return ll;
   }

   //--- 헬퍼: 틱 가치
   double GetTickValue()
   {
      return SymbolInfoDouble(m_cfg.Symbol, SYMBOL_TRADE_TICK_VALUE);
   }

   //--- 헬퍼: 필요 마진
   double GetMarginRequired(double lots, double price)
   {
      double margin = 0;
      OrderCalcMargin(ORDER_TYPE_BUY, m_cfg.Symbol, lots, price, margin);
      return margin;
   }

   //--- 헬퍼: 스왑 (포인트 → 화폐)
   double GetSwapPerLot(int direction)
   {
      // MT5: SWAP_LONG/SHORT는 포인트 단위
      double swap_pts = (direction > 0) ? SymbolInfoDouble(m_cfg.Symbol, SYMBOL_SWAP_LONG)
                                        : SymbolInfoDouble(m_cfg.Symbol, SYMBOL_SWAP_SHORT);
      return swap_pts * SymbolInfoDouble(m_cfg.Symbol, SYMBOL_TRADE_TICK_VALUE);
   }

   //--- 통계 조회
   int GetOpenPositions() const { return ArraySize(m_positions); }
   int GetSignalsGenerated() const { return m_signals_generated; }
   int GetOrdersSent() const { return m_orders_sent; }
   int GetFills() const { return m_fills; }
   bool IsMddHalted() const { return m_mdd_halted; }
   bool IsDayBlocked() const { return m_day_blocked; }
};