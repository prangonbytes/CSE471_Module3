SIZE_CHART = [
    {'eu': 35, 'uk': 2,   'us_m': 3,   'us_w': 5,   'cm': 21.5},
    {'eu': 36, 'uk': 3,   'us_m': 4,   'us_w': 6,   'cm': 22.5},
    {'eu': 37, 'uk': 4,   'us_m': 5,   'us_w': 7,   'cm': 23.0},
    {'eu': 38, 'uk': 5,   'us_m': 6,   'us_w': 8,   'cm': 24.0},
    {'eu': 39, 'uk': 6,   'us_m': 7,   'us_w': 9,   'cm': 24.5},
    {'eu': 40, 'uk': 6.5, 'us_m': 7.5, 'us_w': 9.5, 'cm': 25.0},
    {'eu': 41, 'uk': 7,   'us_m': 8,   'us_w': 10,  'cm': 25.5},
    {'eu': 42, 'uk': 8,   'us_m': 9,   'us_w': 11,  'cm': 26.5},
    {'eu': 43, 'uk': 9,   'us_m': 10,  'us_w': 12,  'cm': 27.0},
    {'eu': 44, 'uk': 10,  'us_m': 11,  'us_w': 13,  'cm': 27.5},
    {'eu': 45, 'uk': 10.5,'us_m': 11.5,'us_w': 13.5,'cm': 28.5},
    {'eu': 46, 'uk': 11,  'us_m': 12,  'us_w': 14,  'cm': 29.0},
    {'eu': 47, 'uk': 12,  'us_m': 13,  'us_w': 15,  'cm': 30.0},
]

def size_row(value):
    return next((row for row in SIZE_CHART if str(row['eu']) == str(value)), None)
