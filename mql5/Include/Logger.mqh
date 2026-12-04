#ifndef OFSV3_PAPER_LOGGER
#define OFSV3_PAPER_LOGGER

enum EVENT_TYPE
{
   EVT_START,
   EVT_SIGNAL,
   EVT_FILL,
   EVT_EXIT,
   EVT_SWAP,
   EVT_DAILY,
   EVT_RISK_BLOCK,
   EVT_ERROR,
   EVT_END,
   EVT_REEL_STATE
};

class CLogger
{
private:
   int m_file;
   string m_profile;

public:
   CLogger() { m_file = INVALID_HANDLE; }

   ~CLogger()
   {
      if(m_file != INVALID_HANDLE)
         FileClose(m_file);
   }

   bool Init(const string symbol, const int magic, const string profile)
   {
      m_profile = profile;
      string stamp = TimeToString(TimeLocal(), TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      StringReplace(stamp, ".", "");
      StringReplace(stamp, ":", "");
      StringReplace(stamp, " ", "_");
      string path = StringFormat("OFSV3\\Logs\\paper_%s_%d_%s_%I64u_%I64d.csv",
                                 symbol, magic, stamp, GetMicrosecondCount(), ChartID());
      m_file = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ, ',', CP_UTF8);
      if(m_file == INVALID_HANDLE)
      {
         PrintFormat("Cannot open paper log %s: %d", path, GetLastError());
         return false;
      }
      FileWrite(m_file, "timestamp", "event_type", "symbol", "magic", "order_id",
                "direction", "price", "volume", "stop_loss", "take_profit", "profit",
                "swap", "commission", "equity", "balance", "margin", "free_margin",
                "quote_price", "spread_points", "profile", "currency", "mode", "comment");
      FileFlush(m_file);
      Print("Paper log (relative to MQL5/Files): ", path);
      return true;
   }

   bool Write(const datetime when, const EVENT_TYPE kind, const string symbol, const int magic,
              const long ticket, const int direction, const double price, const double volume,
              const double sl, const double tp, const double gross, const double swap,
              const double commission, const double equity, const double balance,
              const double margin, const double quote, const double spread,
              const string comment)
   {
      if(m_file == INVALID_HANDLE)
         return false;
      uint written = FileWrite(m_file, TimeToString(when, TIME_DATE | TIME_SECONDS),
                               EnumToString(kind), symbol, magic, ticket,
                               direction > 0 ? "BUY" : (direction < 0 ? "SELL" : "FLAT"),
                               price, volume, sl, tp, gross, swap, commission, equity,
                               balance, margin, equity - margin, quote, spread,
                               m_profile, AccountInfoString(ACCOUNT_CURRENCY),
                               MQLInfoInteger(MQL_TESTER) ? "tester" : "paper", comment);
      if(written == 0)
      {
         Print("Paper log write failed: ", GetLastError());
         return false;
      }
      FileFlush(m_file);
      return true;
   }
};

#endif
