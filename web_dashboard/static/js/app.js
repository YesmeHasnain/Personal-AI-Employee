/* ============================================
   AI EMPLOYEE - COMMAND CENTER JS
   Real-time Dashboard with Animations
   ============================================ */

// ============ STATE ============
let currentPage = 'dashboard';
let ws = null;
let startTime = Date.now();
let charts = {};
let miniChartData = {
    pending: [], progress: [], done: [], approvals: []
};

// ============ INITIALIZATION ============
document.addEventListener('DOMContentLoaded', () => {
    initParticles();
    initCharts();
    initWebSocket();
    updateClock();
    updateUptime();
    fetchStats();
    fetchActivity();

    setInterval(updateClock, 1000);
    setInterval(updateUptime, 1000);
    setInterval(fetchStats, 5000);
    setInterval(fetchActivity, 15000);

    // Counter animation on load
    setTimeout(animateCounters, 600);
});

// ============ PARTICLES ============
function initParticles() {
    const container = document.getElementById('particles');
    if (!container) return;
    for (let i = 0; i < 30; i++) {
        const particle = document.createElement('div');
        particle.className = 'particle';
        particle.style.left = Math.random() * 100 + '%';
        particle.style.animationDelay = Math.random() * 8 + 's';
        particle.style.animationDuration = (6 + Math.random() * 6) + 's';

        const colors = ['#3b82f6', '#8b5cf6', '#10b981', '#06b6d4', '#ec4899'];
        particle.style.background = colors[Math.floor(Math.random() * colors.length)];
        particle.style.width = (2 + Math.random() * 3) + 'px';
        particle.style.height = particle.style.width;

        container.appendChild(particle);
    }
}

// ============ CHARTS ============
function initCharts() {
    // Activity Timeline Chart
    const actCtx = document.getElementById('activityChart');
    if (actCtx) {
        charts.activity = new Chart(actCtx, {
            type: 'line',
            data: {
                labels: getLast7Days(),
                datasets: [{
                    label: 'Tasks Completed',
                    data: [0, 0, 0, 0, 0, 0, 0],
                    borderColor: '#3b82f6',
                    backgroundColor: 'rgba(59, 130, 246, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 4,
                    pointBackgroundColor: '#3b82f6',
                }, {
                    label: 'Actions Taken',
                    data: [0, 0, 0, 0, 0, 0, 0],
                    borderColor: '#8b5cf6',
                    backgroundColor: 'rgba(139, 92, 246, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 4,
                    pointBackgroundColor: '#8b5cf6',
                }]
            },
            options: getChartOptions()
        });
    }

    // Distribution Chart
    const distCtx = document.getElementById('distributionChart');
    if (distCtx) {
        charts.distribution = new Chart(distCtx, {
            type: 'doughnut',
            data: {
                labels: ['Emails', 'WhatsApp', 'Files', 'Approvals', 'Briefings'],
                datasets: [{
                    data: [30, 25, 20, 15, 10],
                    backgroundColor: [
                        'rgba(234, 67, 53, 0.8)',
                        'rgba(37, 211, 102, 0.8)',
                        'rgba(59, 130, 246, 0.8)',
                        'rgba(245, 158, 11, 0.8)',
                        'rgba(139, 92, 246, 0.8)',
                    ],
                    borderWidth: 0,
                    spacing: 4,
                    borderRadius: 6,
                }]
            },
            options: {
                responsive: true,
                cutout: '65%',
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            color: '#94a3b8',
                            padding: 16,
                            font: { size: 12, family: 'Inter' },
                            usePointStyle: true,
                            pointStyleWidth: 10,
                        }
                    }
                },
                animation: {
                    animateRotate: true,
                    duration: 1500,
                }
            }
        });
    }

    // Mini sparkline charts
    initMiniCharts();
}

function initMiniCharts() {
    const miniOptions = {
        responsive: false,
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: { x: { display: false }, y: { display: false } },
        elements: { point: { radius: 0 } },
        animation: { duration: 800 }
    };

    ['pendingMini', 'progressMini', 'doneMini', 'approvalMini'].forEach((id, i) => {
        const ctx = document.getElementById(id);
        if (!ctx) return;
        const colors = ['#3b82f6', '#f59e0b', '#10b981', '#ef4444'];
        charts[id] = new Chart(ctx, {
            type: 'line',
            data: {
                labels: Array(8).fill(''),
                datasets: [{
                    data: Array(8).fill(0).map(() => Math.random() * 5),
                    borderColor: colors[i],
                    backgroundColor: colors[i] + '20',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                }]
            },
            options: miniOptions,
        });
    });
}

function getChartOptions() {
    return {
        responsive: true,
        interaction: { mode: 'index', intersect: false },
        plugins: {
            legend: {
                labels: {
                    color: '#94a3b8',
                    font: { size: 12, family: 'Inter' },
                    usePointStyle: true,
                }
            },
            tooltip: {
                backgroundColor: 'rgba(17, 24, 39, 0.95)',
                titleFont: { family: 'Inter' },
                bodyFont: { family: 'Inter' },
                borderColor: 'rgba(255,255,255,0.1)',
                borderWidth: 1,
                cornerRadius: 8,
                padding: 12,
            }
        },
        scales: {
            x: {
                grid: { color: 'rgba(255,255,255,0.04)' },
                ticks: { color: '#64748b', font: { size: 11 } },
            },
            y: {
                grid: { color: 'rgba(255,255,255,0.04)' },
                ticks: { color: '#64748b', font: { size: 11 } },
                beginAtZero: true,
            }
        },
        animation: { duration: 1000, easing: 'easeOutQuart' }
    };
}

function getLast7Days() {
    const days = [];
    for (let i = 6; i >= 0; i--) {
        const d = new Date();
        d.setDate(d.getDate() - i);
        days.push(d.toLocaleDateString('en-US', { weekday: 'short' }));
    }
    return days;
}

// ============ WEBSOCKET ============
function initWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    try {
        ws = new WebSocket(`${protocol}//${window.location.host}/ws`);
        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            updateDashboardStats(data);
        };
        ws.onclose = () => {
            setTimeout(initWebSocket, 3000);
        };
        ws.onerror = () => {
            console.log('WebSocket not available, using polling');
        };
    } catch (e) {
        console.log('WebSocket connection failed, using polling');
    }
}

// ============ API CALLS ============
async function fetchStats() {
    try {
        const res = await fetch('/api/stats');
        const data = await res.json();
        updateDashboardStats(data);
    } catch (e) {
        // API not available yet, use demo data
        updateDashboardStats({
            needs_action: 0,
            in_progress: 0,
            done_today: 0,
            pending_approval: 0,
        });
    }
}

async function fetchActivity() {
    try {
        const res = await fetch('/api/activity');
        const logs = await res.json();
        updateActivityFeed(logs);
    } catch (e) {
        // API not available
    }
}

async function fetchFiles(folder) {
    try {
        const res = await fetch(`/api/files/${folder}`);
        return await res.json();
    } catch (e) {
        return [];
    }
}

// ============ UI UPDATES ============
function updateDashboardStats(data) {
    animateValue('statPending', data.needs_action || 0);
    animateValue('statProgress', data.in_progress || 0);
    animateValue('statDone', data.done_today || 0);
    animateValue('statApprovals', data.pending_approval || 0);

    // Update badges
    const taskBadge = document.getElementById('taskBadge');
    const approvalBadge = document.getElementById('approvalBadge');
    if (taskBadge) taskBadge.textContent = data.needs_action || 0;
    if (approvalBadge) approvalBadge.textContent = data.pending_approval || 0;

    // Update mini charts
    updateMiniChart('pendingMini', data.needs_action || 0);
    updateMiniChart('progressMini', data.in_progress || 0);
    updateMiniChart('doneMini', data.done_today || 0);
    updateMiniChart('approvalMini', data.pending_approval || 0);
}

function updateMiniChart(chartId, value) {
    const chart = charts[chartId];
    if (!chart) return;
    const data = chart.data.datasets[0].data;
    data.push(value);
    if (data.length > 8) data.shift();
    chart.update('none');
}

function animateValue(elementId, target) {
    const el = document.getElementById(elementId);
    if (!el) return;
    const current = parseInt(el.textContent) || 0;
    if (current === target) return;

    const duration = 600;
    const start = performance.now();

    function update(timestamp) {
        const elapsed = timestamp - start;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(current + (target - current) * eased);
        if (progress < 1) requestAnimationFrame(update);
    }
    requestAnimationFrame(update);
}

function updateActivityFeed(logs) {
    const feed = document.getElementById('activityFeed');
    if (!feed || !logs.length) return;

    const colors = {
        'item_detected': 'blue',
        'system_start': 'green',
        'system_stop': 'red',
        'execute_approved': 'purple',
        'approval': 'green',
        'rejection': 'red',
        'error': 'red',
    };

    feed.innerHTML = logs.slice(0, 10).map(log => {
        const color = colors[log.action_type] || 'blue';
        const time = new Date(log.timestamp).toLocaleTimeString();
        return `
            <div class="activity-item">
                <div class="activity-dot ${color}"></div>
                <div class="activity-content">
                    <p>${log.action_type}: ${log.target || log.notes || ''}</p>
                    <span class="activity-time">${time}</span>
                </div>
            </div>
        `;
    }).join('');
}

// ============ PAGE NAVIGATION ============
function showPage(pageName) {
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.menu-item').forEach(m => m.classList.remove('active'));

    const page = document.getElementById(`page-${pageName}`);
    const menuItem = document.querySelector(`[data-page="${pageName}"]`);

    if (page) {
        page.classList.add('active');
        page.style.animation = 'none';
        page.offsetHeight; // trigger reflow
        page.style.animation = 'pageIn 0.5s ease-out';
    }
    if (menuItem) menuItem.classList.add('active');

    currentPage = pageName;

    // Load page-specific data
    if (pageName === 'tasks') loadTasks();
    if (pageName === 'approvals') loadApprovals();
    if (pageName === 'briefings') loadBriefings();
    if (pageName === 'activity') loadActivityLog();
}

async function loadTasks() {
    const files = await fetchFiles('Needs_Action');
    const list = document.getElementById('taskList');
    if (!list) return;

    if (files.length === 0) {
        list.innerHTML = `
            <div class="empty-state">
                <i class="fas fa-inbox fa-4x"></i>
                <h3>No pending tasks</h3>
                <p>New tasks will appear here when watchers detect activity</p>
            </div>`;
        return;
    }

    list.innerHTML = files.map((f, i) => `
        <div class="task-item animate-fade-up" style="--delay: ${i * 0.05}s">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <strong>${f.name}</strong>
                <span class="badge green">${f.path.split('/')[1] || 'task'}</span>
            </div>
            <p style="font-size:13px;color:var(--text-secondary);margin-bottom:8px">${f.preview.substring(0, 150)}...</p>
            <div style="display:flex;gap:8px;justify-content:flex-end">
                <button class="btn btn-primary" style="flex:0" onclick="processTask('${f.name}')">
                    <i class="fas fa-play"></i> Process
                </button>
            </div>
        </div>
    `).join('');
}

async function loadApprovals() {
    const files = await fetchFiles('Pending_Approval');
    const list = document.getElementById('approvalList');
    if (!list) return;

    if (files.length === 0) {
        list.innerHTML = `
            <div class="empty-state">
                <i class="fas fa-shield-alt fa-4x"></i>
                <h3>No pending approvals</h3>
                <p>Actions requiring your approval will appear here</p>
            </div>`;
        return;
    }

    list.innerHTML = files.map((f, i) => `
        <div class="approval-item animate-fade-up" style="--delay: ${i * 0.05}s">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
                <strong style="font-size:16px">${f.name}</strong>
                <span class="badge" style="background:rgba(239,68,68,0.15);color:#ef4444">Needs Approval</span>
            </div>
            <p style="font-size:13px;color:var(--text-secondary);margin-bottom:16px;white-space:pre-wrap">${f.preview}</p>
            <div style="display:flex;gap:12px;justify-content:flex-end">
                <button class="btn btn-danger" style="flex:0" onclick="rejectAction('${f.name}')">
                    <i class="fas fa-times"></i> Reject
                </button>
                <button class="btn btn-success" style="flex:0" onclick="approveAction('${f.name}')">
                    <i class="fas fa-check"></i> Approve
                </button>
            </div>
        </div>
    `).join('');
}

async function loadBriefings() {
    const files = await fetchFiles('Briefings');
    const list = document.getElementById('briefingList');
    if (!list) return;

    if (files.length === 0) {
        list.innerHTML = `
            <div class="empty-state">
                <i class="fas fa-chart-bar fa-4x"></i>
                <h3>No briefings yet</h3>
                <p>CEO Briefings will be generated weekly by the AI Employee</p>
            </div>`;
        return;
    }

    list.innerHTML = files.map((f, i) => `
        <div class="card glass animate-fade-up" style="--delay: ${i * 0.1}s; padding:24px; margin-bottom:16px">
            <h3 style="margin-bottom:12px"><i class="fas fa-file-alt" style="color:var(--accent-purple)"></i> ${f.name}</h3>
            <div style="font-size:13px;color:var(--text-secondary);white-space:pre-wrap;line-height:1.8">${f.content.substring(0, 500)}</div>
        </div>
    `).join('');
}

async function loadActivityLog() {
    try {
        const res = await fetch('/api/activity');
        const logs = await res.json();
        const table = document.getElementById('activityTable');
        if (!table || !logs.length) return;

        table.innerHTML = `
            <table style="width:100%;border-collapse:collapse">
                <thead>
                    <tr style="border-bottom:2px solid var(--border-color)">
                        <th style="padding:12px;text-align:left;color:var(--text-secondary);font-size:12px">TIME</th>
                        <th style="padding:12px;text-align:left;color:var(--text-secondary);font-size:12px">ACTION</th>
                        <th style="padding:12px;text-align:left;color:var(--text-secondary);font-size:12px">TARGET</th>
                        <th style="padding:12px;text-align:left;color:var(--text-secondary);font-size:12px">RESULT</th>
                    </tr>
                </thead>
                <tbody>
                    ${logs.map(log => `
                        <tr style="border-bottom:1px solid var(--border-color)">
                            <td style="padding:12px;font-size:13px;font-family:'JetBrains Mono',monospace;color:var(--text-muted)">${new Date(log.timestamp).toLocaleString()}</td>
                            <td style="padding:12px;font-size:13px;font-weight:500">${log.action_type}</td>
                            <td style="padding:12px;font-size:13px;color:var(--text-secondary)">${log.target || log.notes || '-'}</td>
                            <td style="padding:12px"><span class="badge ${log.result === 'success' ? 'green' : 'red'}">${log.result || '-'}</span></td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        `;
    } catch (e) {
        // API not available
    }
}

// ============ ACTIONS ============
async function approveAction(filename) {
    try {
        const res = await fetch(`/api/approve/${filename}`, { method: 'POST' });
        const data = await res.json();
        showToast(`Approved: ${filename}`, 'success');
        loadApprovals();
        fetchStats();
    } catch (e) {
        showToast('Failed to approve', 'error');
    }
}

async function rejectAction(filename) {
    try {
        const res = await fetch(`/api/reject/${filename}`, { method: 'POST' });
        const data = await res.json();
        showToast(`Rejected: ${filename}`, 'warning');
        loadApprovals();
        fetchStats();
    } catch (e) {
        showToast('Failed to reject', 'error');
    }
}

function processTask(name) {
    showToast(`Processing: ${name}`, 'info');
}

// ============ UI HELPERS ============
function toggleSidebar() {
    document.getElementById('sidebar').classList.toggle('open');
}

function toggleTheme() {
    const html = document.documentElement;
    const current = html.getAttribute('data-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    const icon = document.getElementById('themeIcon');
    icon.className = next === 'dark' ? 'fas fa-moon' : 'fas fa-sun';
}

function setTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
}

function showNotifications() {
    document.getElementById('notifPanel').classList.toggle('open');
}

function clearNotifications() {
    document.getElementById('notifList').innerHTML = '<p style="text-align:center;padding:20px;color:var(--text-muted)">No notifications</p>';
    document.getElementById('notifDot').style.display = 'none';
}

function refreshWatchers() {
    showToast('Refreshing watchers...', 'info');
    fetchStats();
}

function filterTasks(type) {
    document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
    event.target.classList.add('active');
    loadTasks();
}

function updateClock() {
    const now = new Date();
    const el = document.getElementById('currentTime');
    if (el) {
        el.textContent = now.toLocaleTimeString('en-US', {
            hour: '2-digit', minute: '2-digit', second: '2-digit'
        });
    }
}

function updateUptime() {
    const elapsed = Math.floor((Date.now() - startTime) / 1000);
    const h = Math.floor(elapsed / 3600).toString().padStart(2, '0');
    const m = Math.floor((elapsed % 3600) / 60).toString().padStart(2, '0');
    const s = (elapsed % 60).toString().padStart(2, '0');
    const el = document.getElementById('uptime');
    if (el) el.textContent = `${h}:${m}:${s}`;
}

function animateCounters() {
    document.querySelectorAll('.counter').forEach(el => {
        const target = parseInt(el.getAttribute('data-target')) || 0;
        animateValue(el.id, target);
    });
}

// ============ TOAST NOTIFICATIONS ============
function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    const colors = {
        info: '#3b82f6', success: '#10b981',
        warning: '#f59e0b', error: '#ef4444'
    };
    const icons = {
        info: 'info-circle', success: 'check-circle',
        warning: 'exclamation-triangle', error: 'times-circle'
    };

    toast.style.cssText = `
        position: fixed; bottom: 24px; right: 24px;
        background: var(--bg-secondary); border: 1px solid ${colors[type]}40;
        border-left: 4px solid ${colors[type]};
        padding: 16px 20px; border-radius: 12px;
        display: flex; align-items: center; gap: 12px;
        z-index: 9999; font-size: 14px; font-weight: 500;
        box-shadow: 0 10px 40px rgba(0,0,0,0.3);
        animation: toastIn 0.4s ease-out;
        color: var(--text-primary);
    `;
    toast.innerHTML = `
        <i class="fas fa-${icons[type]}" style="color:${colors[type]};font-size:18px"></i>
        <span>${message}</span>
    `;

    const style = document.createElement('style');
    style.textContent = `
        @keyframes toastIn { from { opacity:0; transform:translateY(20px) scale(0.95); } to { opacity:1; transform:translateY(0) scale(1); } }
        @keyframes toastOut { from { opacity:1; transform:translateY(0); } to { opacity:0; transform:translateY(20px); } }
    `;
    document.head.appendChild(style);
    document.body.appendChild(toast);

    setTimeout(() => {
        toast.style.animation = 'toastOut 0.3s ease-in forwards';
        setTimeout(() => { toast.remove(); style.remove(); }, 300);
    }, 3000);
}
