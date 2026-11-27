//+------------------------------------------------------------------+
//| ExportHistory.mq5                                                |
//| 독립 연구 도구 — 브로커 역사 캔들을 CSV로 내보낸다.               |
//|                                                                  |
//| 안전 경계: 이 스크립트에는 주문 함수(OrderSend/OrderPlace 등)가  |
//| 전혀 없다. 데이터 읽기(FileOpen/CopyRates)만 수행한다.           |
//| "OFSV3 원본"이 아니라 이 저장소의 독립 연구 구현물이다.          |
//|                                                                  |
//| 사용법:                                                          |
//|  1) MT5에서 XAUUSD(또는 XAUUSDm) 차트를 연다.                    |
//|  2) 컴파일은 저장소 CLI로 완료됨(.ex5 준비됨).                    |
//|  3) MT5 터미널에서 Ctrl+N(네비게이터) → 스크립트 →                |
//|     ExportHistory를 XAUUSDm M15 차트에 드래그 → CSV 생성.        |
//|  4) 산출물: %APPDATA%\MetaQuotes\Terminal\Common\Files\*.csv     |
//+------------------------------------------------------------------+
#property copyright "ofsv3-research (independent research tool)"
#property version   "1.00"
#property script_show_inputs

input string          ExportSymbol    = "";                 // "" = 현재 차트 심볼
input ENUM_TIMEFRAMES ExportTimeframe = PERIOD_M15;
input datetime        DateFrom        = D'2026.01.01 00:00';// 시작(브로커 서버시간)
input int             MaxBars         = 200000;             // 상한 안전장치
input string          OutFileName     = "";                 // "" = 자동 생성

void OnStart()
{
   string sym = (ExportSymbol == "") ? _Symbol : ExportSymbol;

   //--- 심볼 존재 확인
   if(!SymbolInfoInteger(sym, SYMBOL_SELECT))
      SymbolSelect(sym, true);

   //--- 캔들 수집 (CopyRates 호출 한도 대비 청크 루프)
   MqlRates rates[];
   ArrayResize(rates, 0);
   datetime to     = TimeCurrent();
   datetime cursor = DateFrom;
   int      periodSec = PeriodSeconds(ExportTimeframe);
   int      total  = 0;

   while(cursor < to && total < MaxBars)
   {
      MqlRates chunk[];
      ArraySetAsSeries(chunk, false);
      int got = CopyRates(sym, ExportTimeframe, cursor, to, chunk);
      if(got <= 0)
      {
         Print("CopyRates 종료: got=", got, " err=", GetLastError(),
               " — 터미널 히스토리 다운로드(차트에서 해당 기간 스크롤)가 필요할 수 있습니다");
         break;
      }
      //--- 자리표시자(빈 히스토리) 걸러내기: time==0 봉은 값이 없다
      int valid = 0;
      datetime lastValid = 0;
      for(int k = 0; k < got; k++)
         if(chunk[k].time > 0) { valid++; lastValid = chunk[k].time; }
      if(valid == 0)
      {
         Print("CopyRates가 빈 히스토리(자리표시자 ", got, "개) 반환 — ",
               "차트에서 해당 기간까지 스크롤해 다운로드하거나 ",
               "도구→옵션→플러그인 '서버에서 히스토리 자동 다운로드' 확인");
         break;
      }
      ArrayResize(rates, total + valid);
      int dst = total;
      for(int k = 0; k < got; k++)
         if(chunk[k].time > 0)
         { rates[dst] = chunk[k]; dst++; }
      total += valid;
      datetime next = lastValid + periodSec;
      if(next <= cursor) break;   // 무진행 방지
      cursor = next;
   }

   if(total == 0)
   {
      Print("내보낼 캔들 없음 — DateFrom/심볼 확인");
      return;
   }

   //--- 파일명
   string fname = OutFileName;
   if(fname == "")
      fname = StringFormat("ofsv3_export_%s_%s.csv", sym, EnumToString(ExportTimeframe));

   int fh = FileOpen(fname, FILE_WRITE | FILE_CSV | FILE_COMMON, ',');
   if(fh == INVALID_HANDLE)
   {
      Print("FileOpen 실패 err=", GetLastError());
      return;
   }

   //--- 메타 헤더 (# 로 시작 — 로더가 주석으로 건너뛴다)
   FileWrite(fh, "#meta_version", "2");
   FileWrite(fh, "#symbol", sym);
   FileWrite(fh, "#timeframe", EnumToString(ExportTimeframe));
   FileWrite(fh, "#digits", IntegerToString((int)SymbolInfoInteger(sym, SYMBOL_DIGITS)));
   FileWrite(fh, "#point", DoubleToString(SymbolInfoDouble(sym, SYMBOL_POINT), 8));
   FileWrite(fh, "#contract_size", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE), 2));
   FileWrite(fh, "#swap_long", DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_LONG), 4));
   FileWrite(fh, "#swap_short", DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_SHORT), 4));
   FileWrite(fh, "#swap_mode", EnumToString((ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(sym, SYMBOL_SWAP_MODE)));
   FileWrite(fh, "#margin_initial", DoubleToString(SymbolInfoDouble(sym, SYMBOL_MARGIN_INITIAL), 2));
   FileWrite(fh, "#spread_floating", SymbolInfoInteger(sym, SYMBOL_SPREAD_FLOAT) ? "true" : "false");
   //--- meta v2: Phase 5 비용/마진/사이징 입력 (read-only — 주문 함수 없음)
   FileWrite(fh, "#volume_min", DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN), 8));
   FileWrite(fh, "#volume_max", DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX), 8));
   FileWrite(fh, "#volume_step", DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), 8));
   FileWrite(fh, "#tick_value", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE), 8));
   FileWrite(fh, "#tick_size", DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE), 8));
   FileWrite(fh, "#swap_rollover3d", EnumToString((ENUM_DAY_OF_WEEK)SymbolInfoInteger(sym, SYMBOL_SWAP_ROLLOVER3DAYS)));
   FileWrite(fh, "#account_leverage", IntegerToString((int)AccountInfoInteger(ACCOUNT_LEVERAGE)));
   FileWrite(fh, "#account_currency", AccountInfoString(ACCOUNT_CURRENCY));
   FileWrite(fh, "#account_balance", DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2));
   FileWrite(fh, "#server_time_now", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS));
   FileWrite(fh, "#exported_bars", IntegerToString(total));
   FileWrite(fh, "#note", "times are BROKER SERVER time (timezone not asserted)");

   //--- 헤더 + 데이터
   FileWrite(fh, "time", "open", "high", "low", "close", "tick_volume", "spread_points");
   for(int i = 0; i < total; i++)
      FileWrite(fh,
                TimeToString(rates[i].time, TIME_DATE | TIME_SECONDS),
                DoubleToString(rates[i].open,  (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
                DoubleToString(rates[i].high,  (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
                DoubleToString(rates[i].low,   (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
                DoubleToString(rates[i].close, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
                IntegerToString(rates[i].tick_volume),
                IntegerToString(rates[i].spread));

   FileClose(fh);
   Print("완료: ", fname, " bars=", total,
         " → Common\\Files (C:\\Users\\<user>\\AppData\\Roaming\\MetaQuotes\\Terminal\\Common\\Files)");
}
//+------------------------------------------------------------------+
