//+------------------------------------------------------------------+
//| Logger.mqh — 구조화 로깅 (Phase 9 Paper Trading)                 |
//| CSV/JSON 라인 단위 출력, MT5 터미널/파일 동시 기록               |
//+------------------------------------------------------------------+
#property copyright "OFSV3 Research"
#property link      "https://github.com/"
#property version   "1.00"
#property strict

#include <Files/File.mqh>

//--- 로그 레벨
enum LOG_LEVEL
{
   LOG_DEBUG = 0,
   LOG_INFO  = 1,
   LOG_WARN  = 2,
   LOG_ERROR = 3
};

//--- 이벤트 타입 (CSV 컬럼과 매핑)
enum EVENT_TYPE
{
   EVT_SIGNAL      = 1,  // 신호 발생
   EVT_ORDER_SEND  = 2,  // 주문 전송(시뮬)
   EVT_FILL        = 3,  // 체결(시뮬)
   EVT_EXIT        = 4,  // 청산(스탑/TP/트레일/최대보유/강제)
   EVT_SWAP        = 5,  // 스왑 적용
   EVT_DAILY       = 6,  // 일일 마감 요약
   EVT_RISK_BLOCK  = 7,  // 위험 한도 차단
   EVT_ERROR       = 8   // 에러
};

//--- 로거 클래스
class CLogger
{
private:
   int            m_file_handle;       // 파일 핸들
   string         m_file_name;         // 파일명
   LOG_LEVEL      m_min_level;         // 최소 출력 레벨
   bool           m_print_terminal;    // 터미널 출력 여부
   bool           m_csv_header_written;// CSV 헤더 작성 여부
   datetime       m_session_start;     // 세션 시작 시간

public:
   //--- 생성자/소멸자
   void CLogger(const string prefix = "paper", const LOG_LEVEL level = LOG_INFO, const bool print_term = true)
   {
      m_min_level      = level;
      m_print_terminal = print_term;
      m_csv_header_written = false;
      m_session_start  = TimeCurrent();

      // 파일명: prefix_YYYYMMDD_HHMMSS.csv
      string timestamp = TimeToString(m_session_start, TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      StringReplace(timestamp, ".", "");
      StringReplace(timestamp, ":", "");
      StringReplace(timestamp, " ", "_");
      m_file_name = prefix + "_" + timestamp + ".csv";

      // 파일 열기 (인스턴스 데이터 폴더: TerminalInfoString(TERMINAL_DATA_PATH) + "\\MQL5\\Files\\OFSV3\\Logs\\")
      string log_dir = TerminalInfoString(TERMINAL_DATA_PATH) + "\\MQL5\\Files\\OFSV3\\Logs\\";
      string rel_log_dir = "OFSV3\\Logs\\";  // MQL5\Files 기준 상대 경로

      // MQL5 샌드박스: FolderCreate/FileOpen 모두 MQL5\Files 기준 **상대 경로**만 허용
      FolderCreate("OFSV3");           // MQL5\Files\OFSV3
      FolderCreate("OFSV3\\Logs");     // MQL5\Files\OFSV3\Logs
      // 결과 무시: 이미 존재해도 OK

      // 파일 열기 전 디렉토리 쓰기 테스트 (상대 경로 사용)
      int test_handle = FileOpen(rel_log_dir + "test_write.tmp", FILE_WRITE | FILE_BIN);
      if(test_handle != INVALID_HANDLE)
      {
         FileClose(test_handle);
         FileDelete(rel_log_dir + "test_write.tmp");
         Print("Logger: Directory writable OK: ", log_dir);
      }
      else
      {
         Print("Logger: Directory NOT writable! err=", GetLastError(), " path=", log_dir);
      }

      m_file_handle = FileOpen(rel_log_dir + m_file_name, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
      if(m_file_handle == INVALID_HANDLE)
      {
         Print("Logger: Failed to open log file: ", m_file_name, " error=", GetLastError());
      }
      else
      {
         WriteCSVHeader();
      }
   }

   void ~CLogger()
   {
      if(m_file_handle != INVALID_HANDLE)
      {
         FileClose(m_file_handle);
         m_file_handle = INVALID_HANDLE;
      }
   }

   //--- CSV 헤더 작성
   void WriteCSVHeader()
   {
      if(m_file_handle == INVALID_HANDLE || m_csv_header_written) return;

      // CSV 컬럼: timestamp,event_type,level,symbol,magic,order_id,direction,price,volume,stop_loss,take_profit,profit,swap,commission,equity,balance,margin,free_margin,comment
      string header = "timestamp,event_type,level,symbol,magic,order_id,direction,price,volume,stop_loss,take_profit,profit,swap,commission,equity,balance,margin,free_margin,comment";
      FileWriteString(m_file_handle, header + "\n");
      m_csv_header_written = true;
   }

   //--- 레벨별 로그 메서드
   void Debug(const string msg, const string context = "") { Log(LOG_DEBUG, msg, context); }
   void Info(const string msg, const string context = "")  { Log(LOG_INFO, msg, context); }
   void Warn(const string msg, const string context = "")  { Log(LOG_WARN, msg, context); }
   void Error(const string msg, const string context = "") { Log(LOG_ERROR, msg, context); }

   //--- 구조화 이벤트 로그 (CSV + 터미널)
   void LogEvent(const EVENT_TYPE type, const string symbol, const int magic,
                 const long order_id, const int direction, const double price,
                 const double volume, const double sl, const double tp,
                 const double profit, const double swap, const double commission,
                 const double equity, const double balance, const double margin,
                 const double free_margin, const string comment = "")
   {
      if(m_file_handle == INVALID_HANDLE) return;

      string ts = TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      string evt_str = EnumToString(type);
      string dir_str = (direction > 0) ? "BUY" : (direction < 0 ? "SELL" : "FLAT");
      string lvl_str = "INFO";

      // CSV 라인 작성
      string line = StringFormat("%s,%s,%s,%s,%d,%lld,%s,%.5f,%.2f,%.5f,%.5f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%s",
                                 ts, evt_str, lvl_str, symbol, magic, order_id, dir_str,
                                 price, volume, sl, tp, profit, swap, commission,
                                 equity, balance, margin, free_margin, comment);

      FileWriteString(m_file_handle, line + "\n");
      FileFlush(m_file_handle);

      // 터미널 출력
      if(m_print_terminal && m_min_level <= LOG_INFO)
      {
         PrintFormat("[%s] %s %s %s vol=%.2f px=%.5f sl=%.5f tp=%.5f pnl=%.2f swp=%.2f com=%.2f eq=%.2f | %s",
                     ts, evt_str, symbol, dir_str, volume, price, sl, tp, profit, swap, commission, equity, comment);
      }
   }

   //--- 단순 텍스트 로그
   void Log(const LOG_LEVEL level, const string msg, const string context = "")
   {
      if(level < m_min_level) return;

      string ts = TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      string lvl_str = EnumToString(level);
      string full_msg = StringFormat("[%s] %s: %s%s", ts, lvl_str, msg, (context != "" ? " | " + context : ""));

      if(m_print_terminal)
      {
         switch(level)
         {
            case LOG_DEBUG: Print("DEBUG: ", full_msg); break;
            case LOG_INFO:  Print(full_msg); break;
            case LOG_WARN:  Print("WARN: ", full_msg); break;
            case LOG_ERROR: Print("ERROR: ", full_msg); break;
         }
      }

      // 파일에도 기록 (CSV가 아닌 일반 텍스트 라인으로)
      if(m_file_handle != INVALID_HANDLE)
      {
         string line = StringFormat("%s,TEXT,%s,,,,,,,,,,,,,,,%s", ts, lvl_str, full_msg);
         FileWriteString(m_file_handle, line + "\n");
         FileFlush(m_file_handle);
      }
   }

   //--- 계좌 상태 스냅샷 로그
   void LogAccountSnapshot(const string symbol, const int magic)
   {
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      double balance = AccountInfoDouble(ACCOUNT_BALANCE);
      double margin = AccountInfoDouble(ACCOUNT_MARGIN);
      double free_margin = AccountInfoDouble(ACCOUNT_FREEMARGIN);

      LogEvent(EVT_DAILY, symbol, magic, 0, 0, 0, 0, 0, 0, 0, 0, 0, equity, balance, margin, free_margin, "account_snapshot");
   }

   //--- 파일 경로 반환
   string GetFileName() const { return m_file_name; }
   int GetFileHandle() const { return m_file_handle; }
};