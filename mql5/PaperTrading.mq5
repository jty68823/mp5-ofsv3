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

//--- 입력 파라미터 (Phase 8g G2 고정값)
input group "=== Phase 9 Paper Trading (G2 Config) ==="
input string  InpSymbol       = "GOLD";          // 심볼
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_M15; // 타임프레임
input int     InpMagic        = 987654321;       // 매직 넘버
input bool    InpDryRun       = true;            // DRY_RUN (항상 true)

input group "=== Risk & Sizing ==="
input double  InpRiskPct      = 0.25;            // 거래당 위험 %
input bool    InpCompounding  = true;            // 복리
input double  InpInitBalance  = 10000.0;         // 초기 자본
input double  InpMaxDailyLoss = 1.0;             // 일일 최대 손실 %
input double  InpMaxDD        = 5.0;             // 최대 에쿼티 낙폭 %
input int     InpMaxPositions = 3;               // 최대 동시 포지션
input double  InpVolStep      = 0.01;            // 랏 스텝
input double  InpVolMin       = 0.01;            // 최소 랏
input double  InpVolMax       = 50.0;            // 최대 랏
input int     InpLeverage     = 1000;            // 레버리지

input group "=== Regime (ADX) ==="
input int     InpAdxPeriod    = 14;              // ADX 기간
input double  InpAdxThresh    = 25.0;            // ADX 임계값

input group "=== Trend Regime (ADX >= 25) ==="
input int     InpTrendLookback   = 20;           // 브레이크아웃 룩백
input double  InpTrendAtrStop    = 3.0;          // ATR 스탑 배수
input double  InpTrendTrail      = 1.8;          // 트레일링 배수
input double  InpTrendTpR        = 1.8;          // 부분익절 R-배수
input double  InpTrendTpRatio    = 0.4;          // 부분익절 비율
input int     InpTrendMaxHold    = 150;          // 최대 보유 봉

input group "=== Range Regime (ADX < 25) ==="
input int     InpRangeBbPeriod   = 20;           // BB 기간
input double  InpRangeBbMult     = 2.0;          // BB 배수
input int     InpRangeRsiPeriod  = 14;           // RSI 기간
input double  InpRangeRsiOs      = 25.0;         // RSI 과매도
input double  InpRangeRsiOb      = 75.0;         // RSI 과매수
input double  InpRangeBbWidthMin = 0.005;        // BB 폭 최소 0.5%
input double  InpRangeAdxMax     = 20.0;         // ADX 최대 20
input double  InpRangeAtrStop    = 1.2;          // ATR 스탑 배수
input int     InpRangeMaxHold    = 36;           // 최대 보유 봉

input group "=== Cost Model ==="
input double  InpSlippagePts   = 1.5;            // 슬리피지 포인트
input double  InpCommission    = 0.0;            // 수수료 $/lot
input int     InpSwapTripleDay = 2;              // 수요일=2

//--- 전역 엔진 인스턴스
CEngine *g_engine = NULL;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   // 설정 구조체 구성
   SConfig cfg;
   cfg.Symbol = InpSymbol;
   cfg.Timeframe = InpTimeframe;
   cfg.Magic = InpMagic;
   cfg.DryRun = InpDryRun;
   cfg.MaxPositions = InpMaxPositions;
   cfg.RiskPerTradePct = InpRiskPct;
   cfg.Compounding = InpCompounding;
   cfg.InitialBalance = InpInitBalance;
   cfg.MaxDailyLossPct = InpMaxDailyLoss;
   cfg.MaxEquityDrawdownPct = InpMaxDD;
   cfg.VolumeStep = InpVolStep;
   cfg.VolumeMin = InpVolMin;
   cfg.VolumeMax = InpVolMax;
   cfg.Leverage = InpLeverage;
   cfg.AdxPeriod = InpAdxPeriod;
   cfg.AdxThreshold = InpAdxThresh;
   cfg.TrendLookback = InpTrendLookback;
   cfg.TrendAtrStopMult = InpTrendAtrStop;
   cfg.TrendTrailingMult = InpTrendTrail;
   cfg.TrendTpRMult = InpTrendTpR;
   cfg.TrendTpRatio = InpTrendTpRatio;
   cfg.TrendMaxHoldBars = InpTrendMaxHold;
   cfg.RangeBbPeriod = InpRangeBbPeriod;
   cfg.RangeBbMult = InpRangeBbMult;
   cfg.RangeRsiPeriod = InpRangeRsiPeriod;
   cfg.RangeRsiOversold = InpRangeRsiOs;
   cfg.RangeRsiOverbought = InpRangeRsiOb;
   cfg.RangeBbWidthMinPct = InpRangeBbWidthMin;
   cfg.RangeAdxMax = InpRangeAdxMax;
   cfg.RangeAtrStopMult = InpRangeAtrStop;
   cfg.RangeMaxHoldBars = InpRangeMaxHold;
   cfg.SpreadPoints = 0; // 실시간 측정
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

   Print("Phase 9 Paper Trading initialized: ", cfg.Symbol, " M15, Magic=", cfg.Magic, " DRY_RUN=", cfg.DryRun);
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

//+------------------------------------------------------------------+
//| Timer function (optional - for periodic logging)                 |
//+------------------------------------------------------------------+
void OnTimer()
{
   // 주기적 계좌 스냅샷 (예: 1시간마다)
   if(g_engine != NULL)
   {
      g_engine.OnTick(); // OnTick과 동일 로직 수행
   }
}