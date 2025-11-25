import sys
import os

# Add the project root path to sys.path to allow importing from the project directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import the `read_toon` function from the `pandas_toon` module
from pandas2toon import read_toon
import pandas as pd

# Set pandas display option to show all columns
pd.set_option('display.max_columns', None)

df = read_toon("data_object.toon" , flatten_nested=True,  format_type="object")
print(df)
print(df.attrs)