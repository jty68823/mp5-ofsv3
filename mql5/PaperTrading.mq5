//+------------------------------------------------------------------+
//| PaperTrading.mq5 — Phase 9 Paper Trading EA                      |
//| DRY_RUN 모드로 실행, 실주문 비활성화                              |
//+------------------------------------------------------------------+
#property copyright "OFSV3 Research"
#property link      "https://github.com/"
#property version   "1.00"
#property strict

#include "Include\Engine.mqh"
#include "Include\Logger.mqh"

//--- 입력 파라미터 (Phase 8h 최적화 파라미터)
input group "=== Phase 9 Paper Trading (Phase 8h Optimized) ==="
input string  InpSymbol       = "GOLD";          // 심볼 (XM Trading: GOLD)
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_M15; // 타임프레임
input int     InpMagic        = 987654321;       // 매직 넘버
input bool    InpDryRun       = true;            // DRY_RUN (항상 true)

input group "=== Reel reconstruction ==="
input ENUM_PAPER_PROFILE InpProfile = PHASE8H_TREND;
input ENUM_REEL_ENTRY_POLICY InpReelEntryPolicy = REEL_ENTRY_NEXT_BAR_MARKET; // 진입 정책: 0=다음봉 시장가, 1=경계 재접촉 지정가, 2=봉중 돌파
input int    InpReelLimitExpiryBars = 1;   // 지정가 만료 (봉 수): 1/3/5
input int    InpReelLookback = 20;          // Inferred
input bool   InpReelUseWicks = false;       // Inferred comparison mode
input double InpReelGridATR = 0.5;         // Inferred grid spacing
input double InpReelBasketDistance = 1.17;  // XAU price units
input int    InpReelLayers = 8;             // Per side, grid tickets only
input int    InpReelMaxPositions = 16;      // Across both sides and breakout tickets
input double InpReelBaseLot = 0.01;
input bool   InpReelAutoLot = true;
input double InpReelReferenceBalance = 50000;
input bool   InpReelUseSession = false;
input int    InpReelSessionEndJST = 23;     // 09:00-23:00 or 09:00-25:00
input int    InpServerUtcMinutes = 0;       // Broker offset during tested period

input group "=== Risk & Sizing (Phase 8h) ==="
input double  InpRiskPct      = 0.25;            // 거래당 위험 %
input bool    InpCompounding  = true;            // 복리
input double  InpInitBalance  = 10000.0;         // 초기 자본
input double  InpMaxDailyLoss = 1.0;             // 일일 최대 손실 %
input double  InpMaxDD        = 5.0;             // 최대 에쿼티 낙폭 %
input int     InpMaxPositions = 3;               // 최대 동시 포지션
input double  InpVolStep      = 0.01;            // 랏 스텝
input double  InpVolMin       = 0.01;            // 최소 랏
input double  InpVolMax       = 50.0;            // 최대 랏
input int     InpLeverage     = 500;             // 레버리지 (MT5 500x)

input group "=== Regime (ADX) - Phase 8h ==="
input int     InpAdxPeriod    = 14;              // ADX 기간
input double  InpAdxThresh    = 30.0;            // ADX 임계값 (Phase 8h: 30으로 상향)
input double  InpAdxPersistence = 25.0;          // ADX 지속성 (완화: 20으로 하향, Phase 8h: 25)
input double  InpAtrMin        = 5.0;            // 최소 ATR (Phase 8h: 5)
input double  InpAtrMax        = 25.0;           // 최대 ATR (완화: 50으로 상향, GOLD M15 ATR 종종 >25)

input group "=== Trend Regime (Phase 8h relaxed) ==="
input int     InpTrendLookback   = 100;          // 브레이크아웃 룩백 (Phase 8h: 100)
input double  InpTrendAtrStop    = 1.5;          // ATR 스탑 배수 (Phase 8h: SL=1.5ATR)
input double  InpTrendTrail      = 2.0;          // 트레일링 배수 (Phase 8h: Trail=2.0ATR)
input double  InpTrendTp1R       = 1.0;          // TP1 R-배수 (Phase 8h: TP1=1.0ATR)
input double  InpTrendTp1Ratio   = 0.5;          // TP1 청산 비율 (Phase 8h: 50%)
input double  InpTrendTp2R       = 3.0;          // TP2 R-배수 (Phase 8h: TP2=3.0ATR)
input int     InpTrendMaxHold    = 96;           // 최대 보유 봉 (Phase 8h: 96봉 = 24시간)

input group "=== Cost Model ==="
input double  InpSlippagePts   = 1.0;            // 슬리피지 (SYMBOL_POINT 단위)
input double  InpCommission    = 5.0;            // 계좌 통화 기준 왕복 수수료 / lot
input int     InpSwapTripleDay = 3;              // 서버 수요일 (일요일=0)

//--- 전역 엔진 인스턴스
CEngine *g_engine = NULL;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   // 설정 구조체 구성 (Phase 8h 파라미터)
   SConfig cfg;
   cfg.Symbol = InpSymbol;
   cfg.Timeframe = InpTimeframe;
   cfg.Magic = InpMagic;
   cfg.DryRun = InpDryRun;
   cfg.Profile = InpProfile;
   cfg.MaxPositions = InpProfile == REEL_GRID_REPLAY ? InpReelMaxPositions : InpMaxPositions;
   cfg.ReelEntryPolicy = InpReelEntryPolicy;
   cfg.ReelLimitExpiryBars = InpReelLimitExpiryBars;
   cfg.UseWicks = InpReelUseWicks;
   cfg.GridATR = InpReelGridATR;
   cfg.BasketDistance = InpReelBasketDistance;
   cfg.Layers = InpReelLayers;
   cfg.BaseLot = InpReelBaseLot;
   cfg.AutoLot = InpReelAutoLot;
   cfg.ReferenceBalance = InpReelReferenceBalance;
   cfg.UseSession = InpReelUseSession;
   cfg.SessionEnd = InpReelSessionEndJST;
   cfg.ServerUtcMinutes = InpServerUtcMinutes;
   cfg.RiskPerTradePct = InpRiskPct;
   cfg.Compounding = InpCompounding;
   cfg.InitialBalance = InpInitBalance;
   cfg.MaxDailyLossPct = InpMaxDailyLoss;
   cfg.MaxEquityDrawdownPct = InpMaxDD;
   cfg.VolumeStep = InpVolStep;
   cfg.VolumeMin = InpVolMin;
   cfg.VolumeMax = InpVolMax;
   cfg.Leverage = InpLeverage;

   // Regime (ADX) - Phase 8h
   cfg.AdxPeriod = InpAdxPeriod;
   cfg.AdxThreshold = InpAdxThresh;
   cfg.AdxPersistence = InpAdxPersistence;
   cfg.AtrMin = InpAtrMin;
   cfg.AtrMax = InpAtrMax;

   // Trend Regime - Phase 8h
   cfg.TrendLookback = InpProfile == PHASE8H_TREND ? InpTrendLookback : InpReelLookback;
   cfg.TrendAtrStopMult = InpTrendAtrStop;
   cfg.TrendTrailingMult = InpTrendTrail;
   cfg.TrendTp1RMult = InpTrendTp1R;
   cfg.TrendTp1Ratio = InpTrendTp1Ratio;
   cfg.TrendTp2RMult = InpTrendTp2R;
   cfg.TrendMaxHoldBars = InpTrendMaxHold;

   cfg.SlippagePoints = InpSlippagePts;
   cfg.CommissionPerLot = InpCommission;
   cfg.SwapTripleWeekday = InpSwapTripleDay;

   // 심볼 확인
   if(!SymbolSelect(cfg.Symbol, true))
   {
      Print("Failed to select symbol: ", cfg.Symbol);
      return INIT_FAILED;
   }

   // 엔진 생성 및 초기화
   g_engine = new CEngine(cfg);
   if(g_engine == NULL)
   {
      Print("Failed to create engine");
      return INIT_FAILED;
   }

   if(!g_engine.Init())
   {
      delete g_engine;
      g_engine = NULL;
      return INIT_FAILED;
   }

   Print("Paper profile ", EnumToString(InpProfile), " initialized: ", cfg.Symbol, " ", EnumToString(cfg.Timeframe), ", Magic=", cfg.Magic, " DRY_RUN=", cfg.DryRun);
   if(InpProfile == PHASE8H_TREND)
      Print("Phase 8h params: ADX>=", cfg.AdxThreshold, ", ATR ", cfg.AtrMin, "-", cfg.AtrMax, ", TP1=", cfg.TrendTp1RMult, "ATR(", (int)(cfg.TrendTp1Ratio*100), "%), TP2=", cfg.TrendTp2RMult, "ATR (remaining), SL=", cfg.TrendAtrStopMult, "ATR, Trail=", cfg.TrendTrailingMult, "ATR");
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(g_engine != NULL)
   {
      delete g_engine;
      g_engine = NULL;
   }
   Print("Phase 9 Paper Trading deinitialized, reason=", reason);
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   if(g_engine != NULL)
   {
      g_engine.OnTick();
   }
}
