"""Existing CLI/function names backed by the shared corrected extractor."""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.feature_extraction import extract_source_file, scan_project, strip_c_like_literals
from shared.source_paths import LANGUAGE_BY_EXTENSION

SUPPORTED_SOURCE_EXTENSIONS = set(LANGUAGE_BY_EXTENSION)

def extract_metrics_from_source(file_path):
    return extract_source_file(file_path)

extract_metrics_from_java = extract_metrics_from_source
extract_metrics_from_python = extract_metrics_from_source
extract_metrics_from_cpp = extract_metrics_from_source

def scan_source_project(project_path):
    return scan_project(project_path)

scan_java_project = scan_source_project

def calculate_max_nested_blocks(code):
    depth = maximum = 0
    for ch in strip_c_like_literals(code):
        if ch == '{':
            depth += 1
            maximum = max(maximum, depth)
        elif ch == '}':
            depth = max(0, depth - 1)
    return maximum

def calculate_max_indentation_depth(lines):
    return max((len(line) - len(line.lstrip(' '))) // 4 for line in lines if line.strip()) if any(line.strip() for line in lines) else 0

if __name__ == '__main__':
    df = scan_source_project('sample_java_project')
    if df.empty:
        print('No supported Java, Python, or C++ files found.')
    else:
        os.makedirs('data', exist_ok=True)
        df.to_csv('data/prediction_input_source_sample.csv', index=False)
        print('Corrected v2 source metrics extracted. The inherited v1 model cannot use these directly.')
