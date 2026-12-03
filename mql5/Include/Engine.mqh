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

//--- 설정 구조체 (Phase 8h 최적화 파라미터)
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
   double         TrendTp2Ratio;       // 0.5 (TP2 50% 청산, Phase 8h)
   int            TrendMaxHoldBars;    // 96 (최대 보유 24시간, Phase 8h)

   //--- 횡보 레짐 (ADX < 20) - 현재 비활성화 (Phase 8g/8h 검증 결과 비수익)
   int            RangeBbPeriod;       // 20
   double         RangeBbMult;         // 2.0
   int            RangeRsiPeriod;      // 14
   double         RangeRsiOversold;    // 30.0
   double         RangeRsiOverbought;  // 70.0
   double         RangeBbWidthMinPct;  // 0.002 (0.2%)
   double         RangeAdxMax;         // 20.0
   double         RangeAtrStopMult;    // 1.0
   int            RangeMaxHoldBars;    // 36

   //--- 비용 모델 (Phase 8h 백테스트 가정)
   double         SpreadPoints;        // 스프레드 포인트 (실시간 측정)
   double         SlippagePoints;      // 슬리피지 포인트 (1 tick = 0.01)
   double         CommissionPerLot;    // 수수료 $/lot (Phase 8h: $5/lot)
   int            SwapTripleWeekday;   // 수요일=2 (0=일, 2=수)
};

//--- 포지션 상태 (시뮬용) - Phase 8h: 듀얼 TP 지원
struct SPosition
{
   long           Ticket;              // 가상 티켓
   int            Direction;           // +1=BUY, -1=SELL
   double         Volume;              // 현재 잔여 랏
   double         EntryPrice;          // 진입가
   double         StopLoss;            // 손절가
   double         Tp1Price;            // TP1 가격 (Phase 8h)
   double         Tp2Price;            // TP2 가격 (Phase 8h)
   datetime       EntryTime;           // 진입 시각 (datetime)
   int            EntryBarIndex;       // 진입 봉 인덱스
   double         HighestPrice;        // 진입 후 최고가 (트레일링용)
   double         LowestPrice;         // 진입 후 최저가 (트레일링용)
   bool           Tp1Taken;            // TP1 청산 여부 (Phase 8h)
   bool           Tp2Taken;            // TP2 청산 여부 (Phase 8h)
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

   //--- 신규 진입 신호 체크 (Phase 8h: 복합 레짐 필터)
   void CheckEntrySignals(const datetime cur_time)
   {
      // 현재 봉 인덱스 0 (최근 확정 봉, m_adx_buf[0])
      int i = 0;

      double adx = m_adx_buf[i];
      double adx_prev = (ArraySize(m_adx_buf) > 1) ? m_adx_buf[1] : adx; // 이전 봉 ADX
      double atr = m_atr_buf[i];
      double close = iClose(m_cfg.Symbol, m_cfg.Timeframe, 1);
      double high = iHigh(m_cfg.Symbol, m_cfg.Timeframe, 1);
      double low = iLow(m_cfg.Symbol, m_cfg.Timeframe, 1);

      if(adx <= 0 || atr <= 0) return;

      // Phase 8h: ATR 필터 (너무 조용한/변동성 큰 장 회피)
      if(atr < m_cfg.AtrMin || atr > m_cfg.AtrMax) return;

      // Phase 8h: ADX 지속성 필터 (이전 봉 ADX도 임계값 이상)
      if(adx_prev < m_cfg.AdxPersistence) return;

      // 레짐 분류: ADX >= 30 추세, ADX < 20 횡보 (20-30은 노트레이드 존)
      bool is_trend = (adx >= m_cfg.AdxThreshold);
      bool is_range = (adx < m_cfg.RangeAdxMax);

      //--- 추세 레짐: 브레이크아웃 100봉 (Phase 8h)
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
      //--- 횡보 레짐: BB + RSI 평균회귀 (Phase 8h 검증 결과 비수익으로 비활성화)
      // 주석 해제하여 활성화 가능 (단, 검증 결과 범위장에서 지속적 손실 발생)
      else if(is_range && false) // 의도적으로 비활성화: false 조건
      {
         // Phase 8h 필터: ADX <= 20 (강한 횡보만)
         if(adx > m_cfg.RangeAdxMax) return;

         double bb_upper = m_bb_upper[i];
         double bb_lower = m_bb_lower[i];
         double bb_mid = m_bb_middle[i];
         double rsi = m_rsi_buf[i];

         // BB 폭 필터: (Upper - Lower) / close >= 0.2% (Phase 8h: 0.002)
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
      // ADX 20-30 구간: 노트레이드 존 (추세도 횡보도 아님)
   }

   //--- 포지션 진입 (시뮬) - Phase 8h: 듀얼 TP 설정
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
      double free_margin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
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

      // TP 가격 계산 (Phase 8h: 듀얼 TP)
      double tp1_dist = 0, tp2_dist = 0;
      if(regime == "TREND")
      {
         tp1_dist = atr * m_cfg.TrendTp1RMult;
         tp2_dist = atr * m_cfg.TrendTp2RMult;
      }
      else
      {
         tp1_dist = atr * m_cfg.RangeAtrStopMult * 2.5; // R=2.5 for range (fallback)
         tp2_dist = tp1_dist;
      }
      double tp1_price = entry_price + dir * tp1_dist;
      double tp2_price = entry_price + dir * tp2_dist;

      // 가상 포지션 생성
      SPosition pos;
      pos.Ticket = m_next_ticket++;
      pos.Direction = dir;
      pos.Volume = lots;
      pos.EntryPrice = entry_price;
      pos.StopLoss = stop_price;
      pos.Tp1Price = tp1_price;
      pos.Tp2Price = tp2_price;
      pos.EntryTime = entry_time;
      pos.EntryBarIndex = m_bars_processed;
      pos.HighestPrice = entry_price;
      pos.LowestPrice = entry_price;
      pos.Tp1Taken = false;
      pos.Tp2Taken = false;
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
                        stop_price, tp1_price, pos.RealizedPnl, 0, commission,
                        equity, AccountInfoDouble(ACCOUNT_BALANCE),
                        AccountInfoDouble(ACCOUNT_MARGIN), free_margin,
                        StringFormat("%s entry %s lots=%.2f atr=%.5f TP1=%.5f TP2=%.5f SL=%.5f", regime, tag, lots, atr, tp1_price, tp2_price, stop_price));
   }

   //--- 포지션 관리 (스탑/TP/트레일/최대보유/강제청산) - Phase 8h: 듀얼 TP, 트레일링 업데이트
   void ManagePositions(const datetime cur_time)
   {
      double bid = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(m_cfg.Symbol, SYMBOL_ASK);
      double atr = m_atr_buf[0];

      for(int i = ArraySize(m_positions) - 1; i >= 0; i--)
      {
         SPosition pos = m_positions[i]; // 복사본 사용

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

         // 2. TP1 체크 (Phase 8h: 듀얼 TP - TP1 = 1.0ATR 50%)
         if(!pos.Tp1Taken)
         {
            bool tp1_hit = false;
            if(pos.Direction > 0 && cur_price >= pos.Tp1Price) tp1_hit = true;
            else if(pos.Direction < 0 && cur_price <= pos.Tp1Price) tp1_hit = true;

            if(tp1_hit)
            {
               double tp1_lots = NormalizeDouble(pos.Volume * m_cfg.TrendTp1Ratio, 2);
               ClosePartialPosition(i, tp1_lots, pos.Tp1Price, "TP1");
               m_positions[i].Tp1Taken = true;
               m_positions[i].Volume -= tp1_lots; // 잔여 수량 업데이트

               // TP1 후: 스탑을 진입가로 이동 (BE) + 트레일링 시작
               m_positions[i].StopLoss = pos.EntryPrice;
            }
         }

         // 3. TP2 체크 (Phase 8h: TP2 = 3.0ATR 50%)
         if(pos.Tp1Taken && !pos.Tp2Taken)
         {
            bool tp2_hit = false;
            if(pos.Direction > 0 && cur_price >= pos.Tp2Price) tp2_hit = true;
            else if(pos.Direction < 0 && cur_price <= pos.Tp2Price) tp2_hit = true;

            if(tp2_hit)
            {
               // 잔여 전체 청산 (TP2 = 50% of original = remaining 50%)
               ClosePosition(i, pos.Tp2Price, "TP2");
               continue;
            }
         }

         // 4. 트레일링 (추세 레짐만, TP1 이후에만 활성화 - Phase 8h)
         if(pos.Regime == "TREND" && pos.Tp1Taken)
         {
            double trail_dist = atr * m_cfg.TrendTrailingMult;
            double new_stop = 0;

            if(pos.Direction > 0)
            {
               new_stop = pos.HighestPrice - trail_dist;
               if(new_stop > pos.StopLoss)
               {
                  m_positions[i].StopLoss = new_stop;
                  if(m_logger != NULL)
                     m_logger.Debug("Trailing stop updated", StringFormat("ticket=%lld new_sl=%.5f", pos.Ticket, new_stop));
               }
            }
            else
            {
               new_stop = pos.LowestPrice + trail_dist;
               if(new_stop < pos.StopLoss)
               {
                  m_positions[i].StopLoss = new_stop;
                  if(m_logger != NULL)
                     m_logger.Debug("Trailing stop updated", StringFormat("ticket=%lld new_sl=%.5f", pos.Ticket, new_stop));
               }
            }
         }

         // 5. 최대 보유 봉 청산
         if(bars_held >= max_hold)
         {
            ClosePosition(i, cur_price, "MAX_HOLD");
            continue;
         }

         // 6. 강제 청산 조건 (MDD 정지 시 전체 청산은 안 함, 신규 진입만 차단)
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