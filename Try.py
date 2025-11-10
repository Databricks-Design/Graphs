import json
import pandas as pd
import os
import glob
import time
from collections import Counter

# --- Configuration ---
API_1_NAME = "API 1 (e.g., Control)"
API_2_NAME = "API 2 (e.g., Test)"

API_1_RESULTS_JSON = 'output/api_1/results.json'
API_2_RESULTS_JSON = 'output/api_2/results.json'

API_1_OUTPUT_DIR = 'output/api_1'
API_2_OUTPUT_DIR = 'output/api_2'
# ---------------------

def format_time(seconds):
    """Helper to convert seconds to a human-readable string."""
    if seconds < 60:
        return f"{seconds:.2f} seconds"
    minutes = seconds / 60
    return f"{minutes:.2f} minutes ({seconds:.2f} s)"

def analyze_csv_outputs(output_dir):
    """Scans all output CSVs to get total rows and failure details."""
    csv_files = glob.glob(os.path.join(output_dir, 'output_part_*.csv'))
    if not csv_files:
        return 0, 0, Counter()

    total_rows = 0
    total_failures = 0
    error_messages = Counter()

    print(f"Analyzing CSVs in {output_dir}...")
    for f in csv_files:
        try:
            # Only read columns we need to be memory efficient
            df = pd.read_csv(f, usecols=['api_success', 'error_msg'], 
                             dtype={'api_success': bool, 'error_msg': str})
            
            total_rows += len(df)
            failures_df = df[df['api_success'] == False]
            total_failures += len(failures_df)
            
            # Count the error messages
            error_messages.update(failures_df['error_msg'].fillna('Unknown Error'))
            
        except Exception as e:
            print(f"  Warning: Could not process file {f}. Error: {e}")
            
    return total_rows, total_failures, error_messages

def print_report(title, val1, val2, name1=API_1_NAME, name2=API_2_NAME):
    """Helper to print a formatted comparison line."""
    print(f"\n{title}:")
    print(f"  - {name1:<20}: {val1}")
    print(f"  - {name2:<20}: {val2}")

def print_errors(error_counter):
    """Helper to format error messages."""
    if not error_counter:
        return "None"
    
    error_str = ""
    for msg, count in error_counter.items():
        error_str += f"\n    - '{msg}': {count:,} times"
    return error_str

# --- 1. Load Data ---
print("Loading results.json files...")
try:
    with open(API_1_RESULTS_JSON, 'r') as f:
        res1 = json.load(f)

    with open(API_2_RESULTS_JSON, 'r') as f:
        res2 = json.load(f)
except FileNotFoundError as e:
    print(f"ERROR: Could not find results file. {e}")
    print("Please make sure both 'output/api_1/results.json' and 'output/api_2/results.json' exist.")
    # Stop execution if files are missing
    raise e

print("Analyzing CSV output files (this may take a moment)...")
total_rows_1, total_failures_1, errors_1 = analyze_csv_outputs(API_1_OUTPUT_DIR)
total_rows_2, total_failures_2, errors_2 = analyze_csv_outputs(API_2_OUTPUT_DIR)
print("...Analysis complete.")

# --- 2. Calculate Metrics ---

# Summary
elapsed_time_1 = res1.get('elapsed_time', 0)
elapsed_time_2 = res2.get('elapsed_time', 0)

throughput_1 = (total_rows_1 / elapsed_time_1 * 60) if elapsed_time_1 else 0
throughput_2 = (total_rows_2 / elapsed_time_2 * 60) if elapsed_time_2 else 0

# Performance
avg_batch_time_1 = res1.get('avg_batch_time', 0)
avg_batch_time_2 = res2.get('avg_batch_time', 0)

total_batches_1 = len(res1.get('batches', []))
total_batches_2 = len(res2.get('batches', []))

# User clarification: "elapsed time is batch time + all processing time"
# This lets us calculate the script's own processing overhead
avg_total_time_per_batch_1 = (elapsed_time_1 / total_batches_1) if total_batches_1 else 0
avg_total_time_per_batch_2 = (elapsed_time_2 / total_batches_2) if total_batches_2 else 0

avg_other_processing_1 = avg_total_time_per_batch_1 - avg_batch_time_1
avg_other_processing_2 = avg_total_time_per_batch_2 - avg_batch_time_2

# Head-to-Head Lag
if elapsed_time_1 == 0 or elapsed_time_2 == 0:
    lag_txns = 0
    print("\nWarning: Cannot calculate Head-to-Head Lag due to zero elapsed time.")
else:
    if elapsed_time_1 < elapsed_time_2:
        faster_api_name = API_1_NAME
        faster_time = elapsed_time_1
        avg_time_per_txn_slower = elapsed_time_2 / total_rows_2
        txns_by_slower_at_finish = faster_time / avg_time_per_txn_slower
        lag_txns = total_rows_2 - txns_by_slower_at_finish
    else:
        faster_api_name = API_2_NAME
        faster_time = elapsed_time_2
        avg_time_per_txn_slower = elapsed_time_1 / total_rows_1
        txns_by_slower_at_finish = faster_time / avg_time_per_txn_slower
        lag_txns = total_rows_1 - txns_by_slower_at_finish

# Reliability
failure_rate_1 = (total_failures_1 / total_rows_1 * 100) if total_rows_1 else 0
failure_rate_2 = (total_failures_2 / total_rows_2 * 100) if total_rows_2 else 0


# --- 3. Print Report ---

print("\n" + "="*80)
print(f"      API PERFORMANCE COMPARISON: {API_1_NAME} vs. {API_2_NAME}")
print("="*80)

print("\n### 📊 AT-A-GLANCE EXECUTIVE SUMMARY ###")
print_report("Total Test Duration", 
             format_time(elapsed_time_1), 
             format_time(elapsed_time_2))
print_report("Overall Throughput", 
             f"{throughput_1:,.0f} transactions/minute", 
             f"{throughput_2:,.0f} transactions/minute")

print("\n### 📈 PERFORMANCE & SPEED DEEP DIVE ###")
print_report("Avg. API Server Time (per batch)", 
             f"{avg_batch_time_1:.4f} s", 
             f"{avg_batch_time_2:.4f} s")
print_report("Avg. Local Processing Time (per batch)", 
             f"{avg_other_processing_1:.4f} s (debatching, saving, etc.)", 
             f"{avg_other_processing_2:.4f} s (debatching, saving, etc.)")
print_report("Avg. Total Time (per batch)", 
             f"{avg_total_time_per_batch_1:.4f} s (API + Local)", 
             f"{avg_total_time_per_batch_2:.4f} s (API + Local)")

print("\n### 🏃 HEAD-TO-HEAD LAG ###")
print(f"  - Faster API: {faster_api_name} (finished in {format_time(faster_time)})")
print(f"  - At that time, the slower API was still {lag_txns:,.0f} transactions behind.")


print("\n### 🛡️ STABILITY & RELIABILITY ###")
print_report("Total Transactions", f"{total_rows_1:,}", f"{total_rows_2:,}")
print_report("Total Failures", f"{total_failures_1:,}", f"{total_failures_2:,}")
print_report("Failure Rate", f"{failure_rate_1:.4f} %", f"{failure_rate_2:.4f} %")
print_report("Error Message Breakdown", 
             print_errors(errors_1), 
             print_errors(errors_2))
print("\n" + "="*80)
print("REPORT COMPLETE")
print("="*80)
