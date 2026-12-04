#ifndef OFSV3_REEL_RULES
#define OFSV3_REEL_RULES

enum ENUM_PAPER_PROFILE
{
   PHASE8H_TREND,           // Existing research benchmark
   REEL_BREAKOUT,           // Observed breakout with selectable comparison
   REEL_GRID_REPLAY         // Breakout plus hypothetical grid, tester only
};

// Chronological CLOSED bars only. Pine-style EMA and Wilder seeds.
class CReelIndicators
{
private:
   int bars, dx_count;
   double prev_high, prev_low, prev_close, plus_dm, minus_dm;
public:
   double fast, slow, atr, adx;

   CReelIndicators() { Reset(); }

   void Reset()
   {
      bars=0; dx_count=0; atr=0; adx=0; plus_dm=0; minus_dm=0;
      fast=0; slow=0; prev_high=0; prev_low=0; prev_close=0;
   }

   void Update(const double high, const double low, const double close)
   {
      double tr = high-low;
      if(bars == 0)
      {
         fast=close;
         slow=close;
      }
      else
      {
         fast += (close-fast)*2.0/21.0;
         slow += (close-slow)*2.0/51.0;
         tr = MathMax(tr, MathMax(MathAbs(high-prev_close), MathAbs(low-prev_close)));
         double up = high-prev_high, down = prev_low-low;
         double plus = up>down && up>0 ? up : 0;
         double minus = down>up && down>0 ? down : 0;
         if(bars<=14)
         {
            plus_dm += plus/14.0;
            minus_dm += minus/14.0;
         }
         else
         {
            plus_dm += (plus-plus_dm)/14.0;
            minus_dm += (minus-minus_dm)/14.0;
         }
         if(bars>=14 && plus_dm+minus_dm>0)
         {
            double dx = 100.0*MathAbs(plus_dm-minus_dm)/(plus_dm+minus_dm);
            if(dx_count<14)
               adx += dx/14.0;
            else
               adx += (dx-adx)/14.0;
            dx_count++;
         }
      }
      if(bars<14)
         atr += tr/14.0;
      else
         atr += (tr-atr)/14.0;
      prev_high=high; prev_low=low; prev_close=close;
      bars++;
   }

   bool Ready() { return bars>=50 && dx_count>=14 && atr>0; }

   int Breakout(const double high, const double low, const double close,
                const double upper, const double lower, const bool wick)
   {
      if(!Ready() || adx<20) return 0;
      if(fast>slow && (wick ? high : close)>upper) return 1;
      if(fast<slow && (wick ? low : close)<lower) return -1;
      return 0;
   }
};

double ReelLotMultiplier(const int level)
{
   const int steps[14]={1,2,3,5,8,13,21,34,55,89,144,233,377,610};
   if(level<0 || level>=14) return 0;
   return steps[level];
}

struct SReelBasket
{
   int count;
   double lots;
   double mean;
   double last;

   void Add(const double price, const double volume)
   {
      double next_lots = lots + volume;
      mean += (price - mean) * volume / next_lots;
      lots = next_lots;
      last = price;
      count++;
   }

   double Target(const int direction, const double distance)
   {
      return mean + direction * distance;
   }
};

int ReelGridTouch(const double high, const double low, const double upper, const double lower)
{
   if(high>=upper) return -1;
   if(low<=lower) return 1;
   return 0;
}
#endif
