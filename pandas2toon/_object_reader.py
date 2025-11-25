# ==============================================================================
#toon/_object_reader.py
# ==============================================================================
"""
Reader and parser classes for TOON format.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
import re
import warnings
import pandas as pd
from typing import Any
DataFrame = pd.DataFrame 

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False



class ToonParser(ABC):
    """Abstract base class for TOON parsers."""
    
    def __init__(
        self,
        lines: list[str],
        flatten_nested: bool = False,
        nested_depth: int = 0,
        format_type: str = "object",
    ) -> None:
        self.data_lines = lines
        self.flatten_nested = flatten_nested
        self.nested_depth = nested_depth
        self.format_type = format_type
    
    @abstractmethod
    def parse(self) -> DataFrame:
        """Parse the TOON data and return a DataFrame."""
        pass
    

class ToonObjectBasicParser(ToonParser):
    """Parser for Basic Object-type TOON format."""


    # HEADER_PATTERN = r"^(?P<table_name>\w+)?\[#?(?P<lengthMarker>\d+)?(?P<N>\d+)(?P<delimiter>[^\]]+)?\]\{(?P<columns>[^\}]+)\}:"
    
    def __init__(self, data_lines, flatten_nested=False, nested_depth=0, format_type="object"):
        super().__init__(data_lines, flatten_nested, nested_depth, format_type)
        self.indent_value = 0  # No indentation for basic objects

    def parse(self) -> DataFrame:
        """Parse object-type TOON data into a DataFrame for basic key-value pairs."""
        data = []
        current_object = {}

        for i, line in enumerate(self.data_lines, 1):
            line = line.strip()

            if line:
                # Match key-value pairs like: name: Alice, age: 30, isStudent: false
                pattern = r"(?P<key>\w+):\s*(?P<value>.+)"
                match = re.match(pattern, line)

                if match:
                    key = match.group("key")
                    value = match.group("value").strip()

                    # Convert the value if it's a boolean or number
                    if value.lower() == "true":
                        value = True
                    elif value.lower() == "false":
                        value = False
                    elif value.isdigit():
                        value = int(value)
                    elif re.match(r"^\d+\.\d+$", value):
                        value = float(value)

                    current_object[key] = value
                else:
                    warnings.warn(
                        f"Line {i} does not match expected key-value pair format: '{line}'",
                        UserWarning,
                        stacklevel=2,
                    )

        # After parsing all lines, convert current_object to a DataFrame
        data.append(current_object)

        # Convert to DataFrame
        df = DataFrame(data)

        # Add additional metadata to DataFrame attributes
        df.attrs["table_name"] = ""  # No table name for basic objects
        df.attrs["lengthMarker"] = ""  # No length marker for basic objects
        df.attrs["indent"] = self.indent_value  # No indentation in basic objects
        df.attrs["format_type"] = self.format_type
        df.attrs["flatten_nested"] = False
        df.attrs["nested_depth"] = self.nested_depth

        return df

class ToonObjectNestedParser(ToonParser):
    """Parser for Nested Object-type TOON format."""
    
    def __init__(self, data_lines, flatten_nested=False, nested_depth=0, format_type="object"):
        super().__init__(data_lines, flatten_nested, nested_depth, format_type)

    def parse(self) -> DataFrame:
        """Parse object-type TOON data into a DataFrame, including nested objects."""
        data = []
        current_object = {}
        indent_stack = []  # Stack to track nested structure: [(indent_level, parent_key, parent_dict)]
        indent_value = None  # Track the indentation size
        base_indent = None  # Track the base indentation level
        base_level_keys = set()  # Track all keys seen at base level
        
        for i, line in enumerate(self.data_lines, 1):
            line = line.rstrip()  # Strip only trailing spaces

            if not line:
                continue


            # Match key-value pairs with optional leading whitespace
            pattern = r"^\s*(?P<key>\w+):\s*(?P<value>.*)$"
            match = re.match(pattern, line)

            if match:
                key = match.group("key")
                value = match.group("value").strip()

                # Calculate the indentation level
                current_indent = len(line) - len(line.lstrip())
                
                # Set base_indent on first line
                if base_indent is None:
                    base_indent = current_indent
                
                # Set indent_value on first indented line (relative to base)
                if indent_value is None and current_indent > base_indent:
                    indent_value = current_indent - base_indent

                # Detect new object: key appears again at base indentation level
                if current_indent == base_indent:
                    # If we've seen this key before at base level and current_object has data
                    if key in base_level_keys and current_object:
                        # Save current object and start a new one
                        data.append(current_object)
                        current_object = {}
                        indent_stack = []
                        base_level_keys = set()
                    
                    # Track this key at base level
                    base_level_keys.add(key)

                # Pop from stack if we've dedented (moved back to previous level)
                while indent_stack and current_indent <= indent_stack[-1][0]:
                    indent_stack.pop()

                # Determine where to place this key-value pair
                if indent_stack:
                    # We're nested - add to the parent's dictionary
                    parent_dict = indent_stack[-1][2]
                    target_dict = parent_dict
                else:
                    # We're at top level
                    target_dict = current_object

                # Handle empty value (this is a parent key for nested object)
                if value == "":
                    # Create a new nested dictionary
                    nested_dict = {}
                    target_dict[key] = nested_dict
                    # Push to stack for tracking nested structure
                    indent_stack.append((current_indent, key, nested_dict))
                else:
                    # Normal key-value pair - convert types
                    converted_value = self.convert_value(value)
                    target_dict[key] = converted_value
                    
            else:
                warnings.warn(
                    f"Line {i} does not match expected key-value pair format: '{line}'",
                    UserWarning,
                    stacklevel=2,
                )

        # After parsing all lines, add the last current_object to data
        if current_object:
            data.append(current_object)

        # Handle flattening based on nested_depth
        if self.flatten_nested or self.nested_depth > 0:
            data = [self.flatten_to_depth(obj, self.nested_depth) for obj in data]

        # Convert to DataFrame
        df = DataFrame(data)

        # Determine table name if all columns share common prefix
        table_name = self._extract_table_name(df.columns)

        # Add metadata to DataFrame attributes


        df.attrs["table_name"] = table_name 
        df.attrs["lengthMarker"] = ""  
        df.attrs["indent"] = indent_value if indent_value is not None else 0
        df.attrs["format_type"] = self.format_type
        df.attrs["flatten_nested"] = self.flatten_nested
        df.attrs["nested_depth"] = self.nested_depth

        return df

    def _extract_table_name(self, columns) -> str | None:
        """
        Extract table name if all columns share a common prefix separated by '.'.
        Returns the common prefix or None if no common prefix exists.
        """
        if len(columns) == 0:
            return None
        
        # Check if all columns contain '.'
        dotted_columns = [col for col in columns if '.' in str(col)]
        
        if len(dotted_columns) == 0 or len(dotted_columns) != len(columns):
            return None
        
        # Extract prefixes (part before first '.')
        prefixes = [str(col).split('.')[0] for col in columns]
        
        # Check if all prefixes are the same
        if len(set(prefixes)) == 1:
            return prefixes[0]
        
        return None

    def convert_value(self, value: str):
        """Convert string values to appropriate Python types."""
        # Handle quoted strings (keep as string, remove quotes)
        if (value.startswith("'") and value.endswith("'")) or \
           (value.startswith('"') and value.endswith('"')):
            return value[1:-1]
        
        # Convert booleans
        if value.lower() == "true":
            return True
        elif value.lower() == "false":
            return False
        
        # Convert numbers
        if value.isdigit():
            return int(value)
        elif re.match(r"^-?\d+\.\d+$", value):
            return float(value)
        
        # Return as string
        return value

    def flatten_object(self, obj: dict[str, Any], parent_key: str = '', SEP: str = '.') -> dict[str, Any]:
        """Recursively flatten nested objects completely."""
        items = []
        
        for k, v in obj.items():
            new_key = f"{parent_key}{SEP}{k}" if parent_key else k

            if isinstance(v, dict):
                # If the value is a nested dictionary, recursively flatten it
                items.extend(self.flatten_object(v, new_key, SEP).items())
            else:
                items.append((new_key, v))

        return dict(items)

    def flatten_to_depth(self, obj: dict[str, Any], depth: int, parent_key: str = '', SEP: str = '.', current_depth: int = 0) -> dict[str, Any]:
        """
        Flatten nested objects up to a specific depth.
        
        Args:
            obj: Dictionary to flatten
            depth: Maximum depth to flatten (0 = fully flatten, >0 = flatten to that depth)
            parent_key: Current parent key for building flattened keys
            SEP: Separator for flattened keys
            current_depth: Current nesting level
            
        Returns:
            Flattened dictionary
        """
        # If depth is 0, flatten completely
        if depth == 0:
            return self.flatten_object(obj, parent_key, SEP)
        
        items = []
        
        for k, v in obj.items():
            new_key = f"{parent_key}{SEP}{k}" if parent_key else k
            
            if isinstance(v, dict):
                # Check if we should continue flattening
                if current_depth < depth:
                    # Continue flattening at this level
                    items.extend(self.flatten_to_depth(v, depth, new_key, SEP, current_depth + 1).items())
                else:
                    # Stop flattening, keep as nested dict
                    items.append((new_key, v))
            else:
                items.append((new_key, v))
        
        return dict(items)