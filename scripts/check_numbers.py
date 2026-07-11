#!/usr/bin/env python3
import sys
from pathlib import Path

def main():
    if len(sys.argv) < 2:
        print("Usage: check_numbers.py <markdown_file>")
        sys.exit(1)
        
    md_path = Path(sys.argv[1])
    if not md_path.exists():
        print(f"Error: {md_path} does not exist")
        sys.exit(1)
        
    content = md_path.read_text(encoding="utf-8")
    
    expected = ["归母净利润", "12.3", "100.0", "15.2%"]
    missing = []
    for item in expected:
        if item not in content:
            missing.append(item)
            
    if missing:
        print(f"Error: Missing expected strings in markdown: {missing}")
        sys.exit(1)
        
    print("All expected strings found in markdown!")
    sys.exit(0)

if __name__ == "__main__":
    main()
