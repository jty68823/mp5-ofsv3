// Compile the same calculation code used by the EA. Only the two math intrinsics need aliases.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <deque>
#include <iostream>
#define MathMax std::fmax
#define MathAbs std::fabs
#include "../../mql5/Include/ReelRules.mqh"

int main()
{
    const double prices[] = {4115.29, 4118.35, 4119.81, 4121.34, 4122.84, 4124.30};
    SReelBasket basket{};
    for (int i = 0; i < 6; ++i)
        basket.Add(prices[i], 0.01 * ReelLotMultiplier(i));
    assert(basket.count == 6 && std::abs(basket.lots - 0.32) < 1e-10);
    assert(std::abs(basket.mean - 4122.398125) < 1e-8);
    assert(std::abs(basket.Target(-1, 1.17) - 4121.228125) < 1e-8);
    assert(ReelLotMultiplier(14) == 0 && ReelLotMultiplier(-1) == 0);
    assert(ReelGridTouch(102, 98, 102, 98) == -1); // Upper touch wins a same-bar tie.
    assert(ReelGridTouch(101, 98, 102, 98) == 1);
    assert(ReelGridTouch(101, 99, 102, 98) == 0);

    CReelIndicators up, down;
    for (int i = 0; i < 50; ++i) {
        up.Update(101+i, 99+i, 100+i);
        down.Update(101-i, 99-i, 100-i);
    }
    assert(up.Ready() && std::abs(up.atr - 2.0) < 1e-10);
    assert(std::abs(up.adx - 100) < 1e-9);
    assert(up.Breakout(150,148,149,149,120,false) == 0);
    assert(up.Breakout(150,148,149,149,120,true) == 1);
    assert(down.Breakout(52,50,51,75,52,false) == -1);

    // Optional stdin: chronological high, low, close separated by whitespace.
    CReelIndicators indicators;
    std::deque<double> highs, lows;
    double high, low, close;
    int longs[2]{}, shorts[2]{};
    while (std::cin >> high >> low >> close) {
        indicators.Update(high, low, close);
        if (highs.size() == 20) {
            for (int wick = 0; wick < 2; ++wick) {
                int side = indicators.Breakout(high, low, close,
                    *std::max_element(highs.begin(), highs.end()),
                    *std::min_element(lows.begin(), lows.end()), wick);
                longs[wick] += side > 0;
                shorts[wick] += side < 0;
            }
            highs.pop_front();
            lows.pop_front();
        }
        highs.push_back(high);
        lows.push_back(low);
    }
    std::cout << longs[0] << ' ' << shorts[0] << ' ' << longs[1] << ' ' << shorts[1] << '\n';
}
