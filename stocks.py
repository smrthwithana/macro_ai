"""The stocks Macro AI tracks. Edit this list to add or remove one.

Each entry is (display name, Yahoo Finance symbol).
NSE itself is listed on BSE only, hence the .BO symbol (BSE code 544937).
Jio Platforms and NSE listed in late 2026, so they have too little history to
be scored yet; they unlock automatically as prices accumulate.
"""

STOCKS = [
    ("Reliance Industries", "RELIANCE.NS"),
    ("HDFC Bank", "HDFCBANK.NS"),
    ("Jio Platforms", "JPL.NS"),
    ("Bharti Airtel", "BHARTIARTL.NS"),
    ("ICICI Bank", "ICICIBANK.NS"),
    ("State Bank of India", "SBIN.NS"),
    ("TCS", "TCS.NS"),
    ("Bajaj Finance", "BAJFINANCE.NS"),
    ("NSE", "544937.BO"),
    ("Larsen & Toubro", "LT.NS"),
    ("Sun Pharma", "SUNPHARMA.NS"),
    ("LIC", "LICI.NS"),
    ("Kotak Mahindra Bank", "KOTAKBANK.NS"),
    ("Hindustan Unilever", "HINDUNILVR.NS"),
    ("Infosys", "INFY.NS"),
]
