"""Campus 2025 chart calculations. Input bars must be ordered by session.
No order placement or messaging. Daily chart results are separate from HTF votes.
"""
import numpy as np
import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar, USMartinLutherKingJr, USPresidentsDay,
    USMemorialDay, USLaborDay, USThanksgivingDay, Holiday, nearest_workday
)


class _MergedMetalSessions(AbstractHolidayCalendar):
    # TV's metal daily bar can span these shortened holiday sessions.
    # Full closures (Christmas, New Year and Good Friday) are not merged.
    rules = [USMartinLutherKingJr, USPresidentsDay, USMemorialDay,
             Holiday('Juneteenth', month=6, day=19, start_date='2022-01-01',
                     observance=nearest_workday),
             Holiday('July 4', month=7, day=4, observance=nearest_workday),
             USLaborDay, USThanksgivingDay]


def completed(frame):
    if frame is None or frame.empty:
        return pd.DataFrame(columns=['timestamp', 'close'])
    d = frame.copy()
    if 'is_complete' in d:
        d = d.loc[d.is_complete.eq(True)]
    if 'timestamp' not in d:
        d = d.rename_axis('timestamp').reset_index()
    d['timestamp'] = pd.to_datetime(d.timestamp).dt.tz_localize(None).dt.normalize()
    if d.timestamp.isna().any() or d.timestamp.duplicated().any():
        raise ValueError('Daily data needs one bar per trading session')
    return d.sort_values('timestamp').reset_index(drop=True)


def metal_dxy(prices, dollar, *, labels='settlement'):
    """Previous completed DXY close. Accept exchange date labels, never raw UTC opens.

    TradingView opening-session dates use the shortened holiday schedule.
    Daily Yahoo candles already use settlement dates. An explicit session_end
    from the exchange takes precedence. Missing history stays missing.
    """
    p, q = completed(prices), completed(dollar)
    if labels not in ('settlement','tv_open'):
        raise ValueError('unknown session label type')
    if p.empty or q.empty:
        return q.iloc[:0]
    sessions = p.timestamp.copy()
    if 'session_end' in p:
        sessions = pd.to_datetime(p.session_end).dt.tz_localize(None).dt.normalize()
    elif labels == 'tv_open':
        holidays = _MergedMetalSessions().holidays(sessions.min(), sessions.max())
        mask = sessions.isin(holidays)
        sessions.loc[mask] = sessions.loc[mask] + pd.offsets.BDay(1)
    # The reference must have settled before the metal session date.
    ref = q[['timestamp','close']].rename(columns={'timestamp':'reference_day'})
    aligned = pd.merge_asof(pd.DataFrame({'settlement':sessions}), ref,
                            left_on='settlement',right_on='reference_day',
                            direction='backward',allow_exact_matches=False,
                            tolerance=pd.Timedelta(days=5))
    return pd.DataFrame({'timestamp':p.timestamp, 'close':aligned.close,
                         'reference_day':aligned.reference_day})


def daily_valuation(price, refs, length, *, metal=False, labels='settlement'):
    from BP_indicators import Valuation
    p = completed(price)
    if p.empty:
        return pd.DataFrame()
    inputs = {}
    for key, value in refs.items():
        q = completed(value)
        if q.empty:
            continue
        if metal and key in ('DX-Y.NYB','TVC:DXY','DXY','DX=F'):
            q = metal_dxy(p, q, labels=labels)
        inputs[key] = q
    if not inputs:
        return pd.DataFrame()
    result = Valuation(length=length, rescale_length=100).calculate(p, inputs)
    # Do not display a stale or warming-up reading as confirmed.
    for k,q in inputs.items():
        available = q.set_index('timestamp').close.reindex(result.index).notna()
        good = available & available.shift(length,fill_value=False)
        if metal and k in ('DX-Y.NYB','TVC:DXY','DXY','DX=F'):
            result.loc[good.rolling(100,min_periods=100).sum().ne(100),'valuation_'+k] = np.nan
        result.loc[~available,'valuation_'+k] = np.nan
    result.iloc[:length+99] = np.nan
    result['valuation_composite'] = result[['valuation_'+k for k in inputs]].mean(axis=1)
    return result


def campus_curve(frame, years=5, projection=45):
    """Daily unscaled pattern from the saved v4 Pine study, never a price target."""
    d = completed(frame)
    if d.empty or years < 1 or not 0 <= projection <= 252:
        return None
    end = d.timestamp.iloc[-1]
    start = end - pd.Timedelta(milliseconds=years*31558464000)
    if d.timestamp.iloc[0] > start + pd.Timedelta(days=7):
        return None
    # Build session ordinals before slicing. Discard an incomplete initial year.
    slots = d.groupby(d.timestamp.dt.year).cumcount()
    valid = (d.timestamp > start) & (slots < 252)
    if d.timestamp.iloc[0].dayofyear > 7:
        valid &= d.timestamp.dt.year != d.timestamp.iloc[0].year
    by_day = d.close.diff()[valid].groupby(slots[valid])
    means = by_day.mean().reindex(range(252))
    counts = by_day.count().reindex(range(252),fill_value=0)
    if (means.notna().sum() < 240 or (counts.iloc[:235] < max(1, years-1)).any()):
        return None
    used = int(means.last_valid_index())
    values = means.iloc[:used+1].fillna(0).to_numpy(copy=True)
    values[0] = 0.0
    curve = values.cumsum()
    curve -= np.arange(used+1) * (curve[-1] / used)
    now = min(int(slots.iloc[-1]),used)
    indices = (now + np.arange(projection+1)) % len(curve)
    return {'through':str(end.date()),'years':years,'session':now+1,
            'curve':curve.tolist(),'projection_bars':projection,
            'offsets':(curve[indices]-curve[now]).tolist()}


def metal_review(prices, refs):
    """Chart readings at the daily 10/30 settings, without averaging across cycles."""
    out = {}
    for n in (10,30):
        result = daily_valuation(prices,refs,n,metal=True)
        if result.empty:
            continue
        out[str(n)] = {key:[{'date':str(t.date()),'value':round(float(x),5)}
                           for t,x in result['valuation_'+key].tail(100).items()
                           if np.isfinite(x)]
                       for key in refs if 'valuation_'+key in result}
    return out


def weekly_display(reports, bar_date):
    """Project the last supplied report to a weekly chart, separate from scoring.
    Only pass reports already public at the chosen cutoff. Carry-forward
    slots are for display and must never be treated as additional reports.
    """
    from BP_indicators import COTIndex
    if reports is None or reports.empty:
        return None
    df = reports.copy().sort_index()
    df.index = pd.DatetimeIndex(df.index).tz_localize(None)
    cutoff = pd.Timestamp(bar_date).tz_localize(None).normalize()
    df = df.loc[df.index <= cutoff]
    if df.empty:
        return None
    last = df.index[-1]
    df.index = df.index.to_period('W-SUN')
    df = df.loc[~df.index.duplicated(keep='last')]
    weeks = pd.period_range(df.index[0],cutoff.to_period('W-SUN'),freq='W-SUN')
    if len(weeks)<26:
        return None
    count = weeks[-1].ordinal-df.index[-1].ordinal
    # No usable chart view when the release gap extends beyond two weeks.
    if count>2:
        return {'report':str(last.date()), 'held_bars':count, 'review_only':True, 'values':{}}
    bars = df.reindex(weeks,method='ffill')
    values = COTIndex(lookback_weeks=26).calculate(bars).iloc[-1]
    return {'report':str(last.date()), 'held_bars':count, 'review_only':True,
            'values':{k:round(float(values[k+'_campus']),2)
                      if pd.notna(values[k+'_campus']) else None
                      for k in ('commercials','large_specs','small_specs')}}

