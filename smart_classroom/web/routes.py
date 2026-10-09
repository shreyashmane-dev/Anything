"""
Web Routes for Smart Classroom Live Dashboard.
Provides REST endpoints and WebSocket streaming for browser monitoring.
"""

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from database.database import db
from attendance.session_manager import session_manager
from attendance.attendance_manager import attendance_manager
from students.student_manager import student_manager
from web.websocket_manager import ws_manager

router = APIRouter()

HTML_DASHBOARD = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Smart Classroom | Live Attendance & Presence</title>
    <style>
        :root {
            --bg-color: #0b0f19;
            --card-bg: #1e293b;
            --card-border: #334155;
            --text-primary: #f8fafc;
            --text-secondary: #94a3b8;
            --accent-blue: #38bdf8;
            --accent-green: #22c55e;
            --accent-red: #ef4444;
            --accent-amber: #f59e0b;
            --accent-purple: #a855f7;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        body { background-color: var(--bg-color); color: var(--text-primary); padding: 24px; }
        .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; padding-bottom: 16px; border-bottom: 1px solid var(--card-border); }
        .brand h1 { font-size: 22px; font-weight: 800; color: var(--accent-blue); }
        .brand p { font-size: 13px; color: var(--text-secondary); }
        .status-pill { display: inline-flex; align-items: center; gap: 8px; background: #052e16; color: var(--accent-green); border: 1px solid #166534; padding: 6px 14px; border-radius: 20px; font-size: 12px; font-weight: 700; }
        .status-dot { width: 8px; height: 8px; background: var(--accent-green); border-radius: 50%; box-shadow: 0 0 8px var(--accent-green); }
        .session-banner { background: #0f172a; border-left: 4px solid var(--accent-blue); padding: 12px 18px; border-radius: 8px; margin-bottom: 20px; font-size: 13px; font-weight: 500; color: var(--text-secondary); }
        .session-banner strong { color: var(--accent-blue); }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 14px; margin-bottom: 24px; }
        .card { background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 10px; padding: 16px; }
        .card h4 { font-size: 11px; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.5px; }
        .card .val { font-size: 28px; font-weight: 800; }
        .feed-container { background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 10px; padding: 18px; }
        .feed-header { font-size: 14px; font-weight: 700; color: var(--text-primary); margin-bottom: 14px; display: flex; justify-content: space-between; }
        table { width: 100%; border-collapse: collapse; text-align: left; font-size: 13px; }
        th { background: #0f172a; color: var(--text-secondary); padding: 10px 12px; border-bottom: 2px solid var(--card-border); font-weight: 600; }
        td { padding: 10px 12px; border-bottom: 1px solid var(--card-border); color: #e2e8f0; }
        tr:hover { background: rgba(255, 255, 255, 0.02); }
        .badge { display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; }
        .badge-present { background: rgba(34, 197, 94, 0.15); color: var(--accent-green); }
        .badge-late { background: rgba(245, 158, 11, 0.15); color: var(--accent-amber); }
        .badge-early { background: rgba(168, 85, 247, 0.15); color: var(--accent-purple); }
        .badge-denied { background: rgba(239, 68, 68, 0.15); color: var(--accent-red); }
        .badge-entry { color: var(--accent-blue); font-weight: 700; }
        .badge-exit { color: #fbbf24; font-weight: 700; }
    </style>
</head>
<body>
    <div class="header">
        <div class="brand">
            <h1>SMART CLASSROOM</h1>
            <p>Live Attendance, Occupancy & Evacuation Monitor</p>
        </div>
        <div class="status-pill" id="ws-status">
            <div class="status-dot"></div>
            <span>LIVE WEBSOCKET CONNECTED</span>
        </div>
    </div>

    <div class="session-banner" id="session-banner">
        Loading active session details...
    </div>

    <div class="grid">
        <div class="card">
            <h4>Total Registered</h4>
            <div class="val" style="color: var(--accent-blue);" id="card-total">0</div>
        </div>
        <div class="card">
            <h4>Present</h4>
            <div class="val" style="color: var(--accent-green);" id="card-present">0</div>
        </div>
        <div class="card">
            <h4>Absent</h4>
            <div class="val" style="color: var(--accent-red);" id="card-absent">0</div>
        </div>
        <div class="card">
            <h4>Late</h4>
            <div class="val" style="color: var(--accent-amber);" id="card-late">0</div>
        </div>
        <div class="card">
            <h4>Currently Inside</h4>
            <div class="val" style="color: #818cf8;" id="card-inside">0</div>
        </div>
        <div class="card">
            <h4>Exited</h4>
            <div class="val" style="color: #cbd5e1;" id="card-exited">0</div>
        </div>
    </div>

    <div class="feed-container">
        <div class="feed-header">
            <span>REAL-TIME RFID ATTENDANCE STREAM</span>
            <span style="font-size: 11px; color: var(--text-secondary);" id="last-update">Waiting for scans...</span>
        </div>
        <table>
            <thead>
                <tr>
                    <th>TIME</th>
                    <th>DIRECTION</th>
                    <th>ROLL NO</th>
                    <th>STUDENT NAME</th>
                    <th>STATUS</th>
                </tr>
            </thead>
            <tbody id="events-body">
                <tr><td colspan="5" style="text-align: center; color: var(--text-secondary);">No events recorded yet.</td></tr>
            </tbody>
        </table>
    </div>

    <script>
        const wsStatus = document.getElementById('ws-status');
        const sessionBanner = document.getElementById('session-banner');
        const eventsBody = document.getElementById('events-body');

        // Fetch Initial State via REST
        async function fetchInitialData() {
            try {
                const resMetrics = await fetch('/api/metrics');
                const metrics = await resMetrics.json();
                updateMetricsUI(metrics);

                const resSession = await fetch('/api/session');
                const session = await resSession.json();
                updateSessionUI(session);

                const resEvents = await fetch('/api/live-events');
                const events = await resEvents.json();
                renderEvents(events);
            } catch (err) {
                console.error('Error fetching initial state:', err);
            }
        }

        function updateMetricsUI(data) {
            document.getElementById('card-total').innerText = data.total || 0;
            document.getElementById('card-present').innerText = data.present || 0;
            document.getElementById('card-absent').innerText = data.absent || 0;
            document.getElementById('card-late').innerText = data.late || 0;
            document.getElementById('card-inside').innerText = data.inside || 0;
            document.getElementById('card-exited').innerText = data.exited || 0;
        }

        function updateSessionUI(session) {
            if (session && session.id) {
                sessionBanner.innerHTML = `<strong>ACTIVE SESSION:</strong> ${session.subject} | Faculty: <strong>${session.faculty}</strong> | Room: <strong>${session.room}</strong> | Started: ${session.start_time}`;
            } else {
                sessionBanner.innerHTML = `No active attendance session in progress.`;
            }
        }

        function renderEvents(list) {
            if (!list || list.length === 0) return;
            eventsBody.innerHTML = '';
            list.forEach(e => prependEventRow(e));
        }

        function prependEventRow(e) {
            const tr = document.createElement('tr');
            let badgeClass = 'badge-present';
            if (e.status === 'LATE') badgeClass = 'badge-late';
            else if (e.status === 'EARLY_EXIT') badgeClass = 'badge-early';
            else if (e.status.includes('DENIED') || e.status.includes('UNKNOWN')) badgeClass = 'badge-denied';

            const dirClass = e.direction === 'ENTRY' ? 'badge-entry' : 'badge-exit';

            tr.innerHTML = `
                <td>${e.time || '--'}</td>
                <td class="${dirClass}">${e.direction || 'ENTRY'}</td>
                <td><strong>${e.roll_no || '--'}</strong></td>
                <td>${e.name || 'Unknown'}</td>
                <td><span class="badge ${badgeClass}">${e.status}</span></td>
            `;
            if (eventsBody.firstChild && eventsBody.firstChild.nodeName === 'TR' && eventsBody.firstChild.children.length === 1) {
                eventsBody.innerHTML = '';
            }
            eventsBody.insertBefore(tr, eventsBody.firstChild);
            document.getElementById('last-update').innerText = `Last update: ${new Date().toLocaleTimeString()}`;
        }

        // Setup WebSocket with Auto-Reconnect
        let socket;
        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            socket = new WebSocket(`${protocol}//${window.location.host}/ws`);

            socket.onopen = () => {
                wsStatus.innerHTML = '<div class="status-dot"></div><span>LIVE WEBSOCKET CONNECTED</span>';
                wsStatus.style.color = 'var(--accent-green)';
            };

            socket.onmessage = (event) => {
                const msg = JSON.parse(event.data);
                if (msg.type === 'EVENT') {
                    prependEventRow(msg.data);
                    if (msg.metrics) updateMetricsUI(msg.metrics);
                } else if (msg.type === 'SESSION') {
                    updateSessionUI(msg.session);
                    if (msg.metrics) updateMetricsUI(msg.metrics);
                }
            };

            socket.onclose = () => {
                wsStatus.innerHTML = '<div class="status-dot" style="background: var(--accent-red); box-shadow: none;"></div><span>DISCONNECTED - RECONNECTING</span>';
                wsStatus.style.color = 'var(--accent-red)';
                setTimeout(connectWebSocket, 2000);
            };
        }

        fetchInitialData();
        connectWebSocket();
    </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def get_dashboard_html():
    return HTML_DASHBOARD


@router.get("/api/session")
async def get_session():
    active = session_manager.get_active_session()
    return active or {}


@router.get("/api/metrics")
async def get_metrics():
    active = session_manager.get_active_session()
    total = student_manager.get_active_student_count()
    if active:
        summary = attendance_manager.get_session_summary(active["id"])
        summary["total"] = total
        return summary
    return {"total": total, "present": 0, "absent": 0, "late": 0, "inside": 0, "exited": 0}


@router.get("/api/live-events")
async def get_live_events():
    active = session_manager.get_active_session()
    if not active:
        return []
    records = attendance_manager.get_live_records(active["id"])
    events = []
    for r in records[:25]:
        direction = "EXIT" if r["exit_time"] else "ENTRY"
        time_str = r["exit_time"] if r["exit_time"] else r["entry_time"]
        events.append({
            "time": time_str,
            "direction": direction,
            "roll_no": r["roll_no"],
            "name": r["name"],
            "status": r["status"],
        })
    return events


@router.get("/api/students")
async def get_students():
    return student_manager.get_all_students(active_only=True)


@router.get("/api/emergency")
async def get_emergency():
    active = session_manager.get_active_session()
    inside = attendance_manager.get_currently_inside(active["id"] if active else None)
    return {"unaccounted_count": len(inside), "unaccounted_students": inside}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection open; receive ping or client messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
