document.addEventListener('DOMContentLoaded', () => {

    const userTableBody = document.getElementById('usersTableBody');
    const searchPlateInput = document.getElementById('searchPlate');
    const violationsFeedBody = document.getElementById('violationsFeedBody');
    const refreshViolationsBtn = document.getElementById('refreshViolationsBtn');

    let localUsersCache = [];

    // =============================================================
    // Modules
    // =============================================================

    async function fetchUsers() {
        if (!userTableBody) return;
        try {
            const res = await fetch(`${API_BASE_URL}/api/admin/users`);
            const data = await res.json();
            if (res.ok) {
                localUsersCache = data;
                renderUsersTable(localUsersCache);
            } else {
                userTableBody.innerHTML = `<tr><td colspan="5" class="px-4 py-8 text-center text-red-500">Error: ${data.error}</td></tr>`;
            }
        } catch (e) {
            userTableBody.innerHTML = `<tr><td colspan="5" class="px-4 py-8 text-center text-red-500">Server Offline.</td></tr>`;
        }
    }

    async function modifyUserStatus(userId, newStatus) {
        try {
            const res = await fetch(`${API_BASE_URL}/api/admin/user/status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ user_id: userId, status: newStatus })
            });
            if (res.ok) {
                // Instantly re-render fetching fresh truth
                await fetchUsers();
            } else {
                alert("Failed to modify user status.");
            }
        } catch (e) {
            alert("Error communicating with API.");
        }
    }

    async function fetchViolations() {
        if (!violationsFeedBody) return;
        try {
            const res = await fetch(`${API_BASE_URL}/api/admin/violations`);
            const data = await res.json();
            if (res.ok) {
                renderViolationsFeed(data);
            } else {
                violationsFeedBody.innerHTML = `<div class="p-4 text-red-400 text-sm">Failed to load.</div>`;
            }
        } catch (e) {
            violationsFeedBody.innerHTML = `<div class="p-4 text-red-400 text-sm">Offline feed.</div>`;
        }
    }

    // =============================================================
    // Render Engines
    // =============================================================

    function renderUsersTable(usersData) {
        userTableBody.innerHTML = '';
        if (usersData.length === 0) {
             userTableBody.innerHTML = `<tr><td colspan="5" class="px-4 py-4 text-center text-slate-500">No users found.</td></tr>`;
             return;
        }

        usersData.forEach(user => {
            if (user.role === 'admin') return; // Hide admin tier generally from typical ops list for safety

            const tr = document.createElement('tr');
            tr.className = "hover:bg-slate-800/30 transition-colors";
            
            // Status style pill
            let statusBadge = "";
            let actionBtn = "";
            if (user.status === 'Active') {
                statusBadge = `<span class="bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 px-2 py-1 rounded text-xs font-semibold">Active</span>`;
                actionBtn = `<button class="text-yellow-400 hover:text-yellow-300 mr-3 transition-colors action-btn" data-id="${user.userid}" data-type="Flagged">Flag</button>
                             <button class="text-red-400 hover:text-red-300 transition-colors action-btn" data-id="${user.userid}" data-type="Deactivated">Deactivate</button>`;
            } else if (user.status === 'Flagged') {
                statusBadge = `<span class="bg-yellow-500/10 text-yellow-400 border border-yellow-500/20 px-2 py-1 rounded text-xs font-semibold">Flagged</span>`;
                actionBtn = `<button class="text-emerald-400 hover:text-emerald-300 mr-3 transition-colors action-btn" data-id="${user.userid}" data-type="Active">Restore</button>
                             <button class="text-red-400 hover:text-red-300 transition-colors action-btn" data-id="${user.userid}" data-type="Deactivated">Deactivate</button>`;
            } else {
                statusBadge = `<span class="bg-red-500/10 text-red-400 border border-red-500/20 px-2 py-1 rounded text-xs font-semibold">Blocked</span>`;
                actionBtn = `<button class="text-emerald-400 hover:text-emerald-300 transition-colors action-btn" data-id="${user.userid}" data-type="Active">Restore</button>`;
            }

            tr.innerHTML = `
                <td class="px-4 py-4 font-medium text-white">${user.username}</td>
                <td class="px-4 py-4 text-slate-400">${user.flatnumber || '-'}</td>
                <td class="px-4 py-4 font-mono text-purple-400 tracking-wider">${user.licenseplate}</td>
                <td class="px-4 py-4">${statusBadge}</td>
                <td class="px-4 py-4 text-right text-xs uppercase tracking-wider font-bold">
                    ${actionBtn}
                </td>
            `;
            userTableBody.appendChild(tr);
        });

        // Bind clicks newly instantiated
        document.querySelectorAll('.action-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const uid = e.target.getAttribute('data-id');
                const ttype = e.target.getAttribute('data-type');
                modifyUserStatus(uid, ttype);
            });
        });
    }

    function renderViolationsFeed(violationsData) {
        violationsFeedBody.innerHTML = '';
        if (violationsData.length === 0) {
            violationsFeedBody.innerHTML = `<div class="p-4 text-center text-slate-500 italic text-sm">No historical violations located.</div>`;
            return;
        }

        violationsData.forEach(vio => {
            // Reformat time
            const tdate = new Date(vio.violationtime);
            const timeString = tdate.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
            
            const card = document.createElement('div');
            card.className = "p-3 border-b border-slate-800 flex flex-col hover:bg-slate-800/30 transition-colors";
            
            let color = "text-yellow-400";
            if (vio.severity === "Critical") color = "text-red-500";
            else if (vio.severity === "High") color = "text-orange-500";

            card.innerHTML = `
                <div class="flex justify-between items-center mb-1">
                    <span class="text-sm font-semibold text-white tracking-wide">${vio.blockname}</span>
                    <span class="text-xs text-slate-500 font-mono">${timeString}</span>
                </div>
                <div class="flex justify-between items-center">
                    <span class="text-xs font-semibold ${color} uppercase tracking-wider">${vio.severity} Overage</span>
                    <span class="text-xs border border-slate-700 bg-slate-900 rounded px-2 py-0.5 text-slate-300">${vio.excessvehicles}</span>
                </div>
            `;
            violationsFeedBody.appendChild(card);
        });
    }

    // =============================================================
    // Initialization & Bound Listeners
    // =============================================================

    let debounceTimer;
    if (searchPlateInput) {
        searchPlateInput.addEventListener('input', (e) => {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(() => {
                const query = e.target.value.trim().toUpperCase();
                if (query === "") {
                    renderUsersTable(localUsersCache);
                } else {
                    const filtered = localUsersCache.filter(u => u.licenseplate && u.licenseplate.toUpperCase().includes(query));
                    renderUsersTable(filtered);
                }
            }, 300); // 300ms Debounce
        });
    }

    if (refreshViolationsBtn) {
        refreshViolationsBtn.addEventListener('click', fetchViolations);
    }

    // Auto Execution Phase (Only if on admin.html)
    if (window.location.pathname.endsWith('admin.html')) {
        fetchUsers();
        fetchViolations();
        
        // Setup polling for live feed
        setInterval(() => {
            fetchViolations();
        }, 15000);
    }

});
