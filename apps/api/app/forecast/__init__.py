"""Forecast maths: turning the Judge's raw number into a published chance, and scoring chances.

`calibrate` shrinks, clamps and bands a raw probability (the only place a float
probability is rounded to the integer 1-99 that every screen shows); `brier`
scores resolved forecasts and builds reliability buckets.

Spec: design/dost/logic/forecast-and-calibration.md §2 and §5.
"""
