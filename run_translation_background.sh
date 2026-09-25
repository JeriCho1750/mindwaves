#!/bin/bash

# MindWaves Background Translation Script
# Runs translation in background with progress tracking

# Resolve project root as folder of this script
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_FILE="$SCRIPT_DIR/translation.log"
PID_FILE="$SCRIPT_DIR/translation.pid"
STATUS_FILE="$SCRIPT_DIR/translation_status.txt"

# Function to log with timestamp
log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# Function to update status
update_status() {
    echo "$1" > "$STATUS_FILE"
    log_message "STATUS: $1"
}

# Function to check if translation is running
is_running() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if ps -p "$PID" > /dev/null 2>&1; then
            return 0  # Running
        else
            rm -f "$PID_FILE"
            return 1  # Not running
        fi
    else
        return 1  # Not running
    fi
}

# Function to start translation
start_translation() {
    if is_running; then
        echo "Translation is already running (PID: $(cat $PID_FILE))"
        return 1
    fi
    
    log_message "Starting background translation process..."
    update_status "STARTING"
    
    # Start translation in background
    nohup bash -c "
        cd '$SCRIPT_DIR'
        
        # Languages to translate
        LANGUAGES=('de' 'fr' 'es' 'it' 'pt' 'nl' 'pl' 'uk')
        
        for lang in \"\${LANGUAGES[@]}\"; do
            echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Processing language: \$lang\" >> '$LOG_FILE'
            echo \"TRANSLATING: \$lang\" > '$STATUS_FILE'
            
            # Site texts
            echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Site texts for \$lang\" >> '$LOG_FILE'
            docker-compose exec -T web python manage.py translate_site_texts --lang=\"\$lang\" --overwrite-all >> '$LOG_FILE' 2>&1
            
            if [ \$? -ne 0 ]; then
                echo \"ERROR: Site texts for \$lang\" > '$STATUS_FILE'
                echo \"[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: Site texts failed for \$lang\" >> '$LOG_FILE'
                break
            fi
            
            # Resources
            echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Resources for \$lang\" >> '$LOG_FILE'
            docker-compose exec -T web python manage.py translate_content_translations --models=resources --langs=\"\$lang\" --overwrite-all >> '$LOG_FILE' 2>&1
            
            if [ \$? -ne 0 ]; then
                echo \"ERROR: Resources for \$lang\" > '$STATUS_FILE'
                echo \"[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: Resources failed for \$lang\" >> '$LOG_FILE'
                break
            fi
            
            # Articles
            echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Articles for \$lang\" >> '$LOG_FILE'
            docker-compose exec -T web python manage.py translate_content_translations --models=articles --langs=\"\$lang\" --overwrite-all >> '$LOG_FILE' 2>&1
            
            if [ \$? -ne 0 ]; then
                echo \"ERROR: Articles for \$lang\" > '$STATUS_FILE'
                echo \"[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: Articles failed for \$lang\" >> '$LOG_FILE'
                break
            fi
            
            echo \"COMPLETED: \$lang\" > '$STATUS_FILE'
            echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Completed language: \$lang\" >> '$LOG_FILE'
            
            # Check budget
            REMAINING=\$(docker-compose exec -T web python manage.py shell -c \"
from main.services.translation_service import remaining_budget
print(remaining_budget())
\" 2>/dev/null | tail -1 | tr -d '\\r')
            
            if [ \"\$REMAINING\" -lt 1000 ]; then
                echo \"BUDGET_EXHAUSTED\" > '$STATUS_FILE'
                echo \"[$(date '+%Y-%m-%d %H:%M:%S')] Budget exhausted, stopping\" >> '$LOG_FILE'
                break
            fi
            
            # Wait between languages
            sleep 60
        done
        
        echo "FINISHED" > '$STATUS_FILE'
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] Translation process completed" >> '$LOG_FILE'
        rm -f '$PID_FILE'
    " >> "$LOG_FILE" 2>&1 &
    
    # Save PID
    echo $! > "$PID_FILE"
    log_message "Translation started in background (PID: $!)"
    echo "Translation started! Use './run_translation_background.sh status' to check progress"
}

# Function to stop translation
stop_translation() {
    if is_running; then
        PID=$(cat "$PID_FILE")
        log_message "Stopping translation process (PID: $PID)..."
        kill "$PID"
        rm -f "$PID_FILE"
        update_status "STOPPED"
        echo "Translation stopped"
    else
        echo "Translation is not running"
    fi
}

# Function to show status
show_status() {
    echo "🌊 MindWaves Translation Background Status"
    echo "=========================================="
    
    if is_running; then
        PID=$(cat "$PID_FILE")
        echo "🔄 Status: RUNNING (PID: $PID)"
    else
        echo "⏸️  Status: NOT RUNNING"
    fi
    
    if [ -f "$STATUS_FILE" ]; then
        CURRENT_STATUS=$(cat "$STATUS_FILE")
        echo "📊 Current: $CURRENT_STATUS"
    fi
    
    echo ""
    echo "📈 Translation Progress:"
    docker-compose exec -T web python manage.py translation_status 2>/dev/null
    
    echo ""
    echo "📋 Recent Log (last 10 lines):"
    if [ -f "$LOG_FILE" ]; then
        tail -10 "$LOG_FILE"
    else
        echo "No log file found"
    fi
}

# Function to show logs
show_logs() {
    if [ -f "$LOG_FILE" ]; then
        tail -f "$LOG_FILE"
    else
        echo "No log file found"
    fi
}

# Main script logic
case "$1" in
    start)
        start_translation
        ;;
    stop)
        stop_translation
        ;;
    status)
        show_status
        ;;
    logs)
        show_logs
        ;;
    restart)
        stop_translation
        sleep 2
        start_translation
        ;;
    *)
        echo "Usage: $0 {start|stop|status|logs|restart}"
        echo ""
        echo "Commands:"
        echo "  start   - Start translation in background"
        echo "  stop    - Stop background translation"
        echo "  status  - Show current status and progress"
        echo "  logs    - Show live logs"
        echo "  restart - Restart translation process"
        exit 1
        ;;
esac
