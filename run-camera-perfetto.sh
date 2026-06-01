#!/bin/bash

# Perfetto Frame Drop Checker for Camera Scenario
# Usage: ./run-camera-perfetto.sh

set -e

SERIAL="R3CX80PS25K"
SCENARIO="cuj-11-camera"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if device is connected
check_device() {
    print_status "Checking device connection..."
    local device_count=$(adb -s "$SERIAL" devices | grep -c "$SERIAL\tdevice")
    if [ "$device_count" -eq 0 ]; then
        print_error "Device $SERIAL not found or not connected."
        exit 1
    fi
    print_status "Device $SERIAL connected."
}

# Start Perfetto trace
start_trace() {
    print_status "Starting Perfetto trace..."
    # Use simpleperf to start perfetto trace
    # This captures frame timeline and other performance data
    adb -s "$SERIAL" shell atrace --async_start -b 4096 -t 30 gfx view wm am sm pm audio video camera hal res dalvik rs power database network webview bionic resguard input
    print_status "Perfetto trace started."
}

# Stop Perfetto trace
stop_trace() {
    print_status "Stopping Perfetto trace..."
    adb -s "$SERIAL" shell atrace --async_stop
    print_status "Perfetto trace stopped."
}

# Run camera scenario
run_camera_scenario() {
    print_status "Running camera scenario..."
    # Launch camera app
    adb -s "$SERIAL" shell am start -W -a android.media.action.STILL_IMAGE_CAMERA
    
    # Wait for camera to be ready
    sleep 3
    
    # Take a picture (simulate user interaction)
    # This might need adjustment based on camera app UI
    print_status "Taking picture..."
    adb -s "$SERIAL" shell input keyevent KEYCODE_FOCUS
    sleep 1
    adb -s "$SERIAL" shell input keyevent KEYCODE_CAMERA
    
    # Wait for capture to complete
    sleep 2
    
    # Go back to home
    adb -s "$SERIAL" shell input keyevent KEYCODE_HOME
    print_status "Camera scenario completed."
}

# Pull trace files
pull_trace_files() {
    print_status "Pulling trace files..."
    local trace_dir="perfetto_traces"
    mkdir -p "$trace_dir"
    
    # Pull trace file (path may vary)
    local trace_file="trace.txt"
    if adb -s "$SERIAL" shell ls /data/local/traces/trace.txt > /dev/null 2>&1; then
        adb -s "$SERIAL" pull /data/local/traces/trace.txt "$trace_dir/$trace_file"
        print_status "Trace file pulled to $trace_dir/$trace_file"
    else
        print_warning "Trace file not found at /data/local/traces/trace.txt"
    fi
}

# Analyze frame drops
analyze_frame_drops() {
    print_status "Analyzing frame drops..."
    local trace_dir="perfetto_reports"
    mkdir -p "$trace_dir"
    
    # Check for frame timeline data
    if [ -f "perfetto_traces/trace.txt" ]; then
        # Simple analysis for frame drops
        # Count frames that missed vs presented
        local frame_data=$(grep -i "frame timeline" perfetto_traces/trace.txt | head -20)
        
        if [ -n "$frame_data" ]; then
            print_status "Frame timeline data found:"
            echo "$frame_data"
            
            # Count dropped frames (this is a simplified example)
            local dropped_frames=$(grep -c "missed" perfetto_traces/trace.txt || true)
            local total_frames=$(grep -c "frame" perfetto_traces/trace.txt || true)
            
            if [ "$total_frames" -gt 0 ]; then
                local drop_rate=$(echo "scale=2; ($dropped_frames / $total_frames) * 100" | bc -l 2>/dev/null || echo "N/A")
                print_status "Dropped frames: $dropped_frames"
                print_status "Total frames: $total_frames"
                print_status "Frame drop rate: ${drop_rate}%"
            fi
        else
            print_warning "Frame timeline data not found in trace."
        fi
    else
        print_warning "No trace file found for analysis."
    fi
}

# Generate summary
generate_summary() {
    print_status "Generating summary..."
    local summary_file="perfetto_summary.txt"
    
    cat > "$summary_file" << EOF
Perfetto Frame Drop Analysis Summary
====================================
Scenario: $SCENARIO
Device: $SERIAL
Date: $(date)

Analysis Results:
EOF
    
    if [ -f "perfetto_reports/frame_analysis.txt" ]; then
        cat perfetto_reports/frame_analysis.txt >> "$summary_file"
    fi
    
    print_status "Summary written to $summary_file"
}

# Main execution
main() {
    print_status "Starting Perfetto Frame Drop Check for Camera Scenario..."
    
    # Check device connection
    check_device
    
    # Start trace
    start_trace
    
    # Run camera scenario
    run_camera_scenario
    
    # Stop trace
    stop_trace
    
    # Pull trace files
    pull_trace_files
    
    # Analyze frame drops
    analyze_frame_drops
    
    # Generate summary
    generate_summary
    
    print_status "Perfetto Frame Drop Check completed!"
    print_status "Check the output files in perfetto_traces/ and perfetto_reports/ directories."
}

# Handle script interruption
cleanup() {
    print_warning "Script interrupted. Cleaning up..."
    # Stop trace if running
    adb -s "$SERIAL" shell atrace --async_stop > /dev/null 2>&1 || true
    exit 1
}

trap cleanup INT TERM

# Run main function
main "$@"