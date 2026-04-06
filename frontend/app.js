const API_BASE_URL = 'http://localhost:5000';

const currentUser = JSON.parse(localStorage.getItem('letmein_user') || 'null');
const isAuthPage = window.location.pathname.endsWith('login.html') || window.location.pathname.endsWith('register.html');
const isAdminPage = window.location.pathname.endsWith('admin.html');
const isDashboardPage = window.location.pathname.endsWith('dashboard.html');

if (!currentUser && !isAuthPage) {
    window.location.href = 'login.html';
} else if (currentUser) {
    if (isAuthPage || window.location.pathname.endsWith('/')) {
        window.location.href = currentUser.role === 'admin' ? 'admin.html' : 'dashboard.html';
    } else if (isAdminPage && currentUser.role !== 'admin') {
        window.location.href = 'dashboard.html';
    }
}

document.addEventListener('DOMContentLoaded', () => {
    
    if (currentUser && !isAuthPage) {
        const welcomeMessage = document.getElementById('welcomeMessage');
        if (welcomeMessage) {
            welcomeMessage.innerHTML = `<span class="text-slate-400">Welcome, <span class="text-emerald-400 font-bold">${currentUser.name}</span>!</span>`;
        }
    }
    // --- DOM References ---
    const statusGrid = document.getElementById('statusGrid');
    const refreshBtn = document.getElementById('refreshStatusBtn');
    
    const form = document.getElementById('predictionForm');
    const vehicleSelect = document.getElementById('vehicleSelect');
    const daySelect = document.getElementById('daySelect');
    const hourSelect = document.getElementById('hourSelect');
    
    const resultsContainer = document.getElementById('predictionResultsContainer');
    const knnResult = document.getElementById('knnResult');
    const lrResult = document.getElementById('lrResult');
    const uncertaintyFlag = document.getElementById('uncertaintyFlag');

    const gateForm = document.getElementById('gateForm');
    const licensePlateInput = document.getElementById('licensePlateInput');
    const gateResult = document.getElementById('gateResult');

    let forecastChart = null;

    // --- Module: Utility ---
    function getVehicleIcon(type) {
        if(type === 'Bike') return '🏍️';
        if(type === 'SUV') return '🚙';
        if(type === 'Electric') return '⚡';
        return '🚗';
    }

    // =============================================================
    // Module: Live Tower Grid Polling
    // =============================================================
    async function fetchLiveStatus() {
        if(!statusGrid) return;
        statusGrid.innerHTML = '<p class="text-slate-400 animate-pulse">Querying PostgreSQL Clusters...</p>';
        
        try {
            const res = await fetch(`${API_BASE_URL}/live`);
            if(!res.ok) throw new Error("API Failure");
            
            const blocks = await res.json();
            statusGrid.innerHTML = '';
            
            // Update the Last Updated timestamp
            const tick = document.getElementById('lastUpdatedTick');
            if (tick) {
                tick.innerText = 'Last Updated: ' + new Date().toLocaleTimeString();
            }

            blocks.forEach(b => {
                // Dynamic Violation Injection
                const isViolation = b.violation === 'Yes';
                const isOverCapacity = b.is_violation || false;
                
                // Border styling based on violation state
                let borderClass = 'border-slate-700 hover:border-blue-500/50';
                if (isOverCapacity) {
                    borderClass = 'border-orange-500 shadow-orange-500/30 shadow-lg neon-orange-glow';
                } else if (isViolation) {
                    borderClass = 'border-orange-500 shadow-orange-500/20 shadow-lg';
                }
                
                // Congestion bar color: Neon Orange for violations, red for high, green for normal
                const displayOccupancy = Math.min(100, b.occupancy);
                let barColorClass = 'bg-emerald-500';
                if (isOverCapacity) {
                    barColorClass = 'neon-orange-bar animate-pulse';
                } else if (b.occupancy > 85) {
                    barColorClass = 'bg-red-500';
                }
                const textColorClass = isOverCapacity ? 'orange' : (b.occupancy > 85 ? 'red' : 'emerald');
                const textColorFull = isOverCapacity ? 'text-orange-400' : (b.occupancy > 85 ? 'text-red-400' : 'text-emerald-400');
                
                // Badges
                let badges = '';
                if (isViolation) badges += `<span class="px-2 py-1 bg-orange-500/20 text-orange-400 text-xs font-bold rounded-full border border-orange-500/50 animate-pulse">Alert!</span> `;
                if (isOverCapacity) badges += `<span class="px-2 py-1 bg-orange-500/20 text-orange-400 text-xs font-bold rounded-full border border-orange-500/50 animate-pulse">OVER-CAPACITY</span>`;

                const card = `
                <div class="bg-slate-800/80 backdrop-blur-sm border ${borderClass} p-6 rounded-2xl transition-all duration-300 transform hover:-translate-y-1">
                    <div class="flex justify-between items-start mb-4">
                        <div>
                            <h4 class="text-xl font-bold text-white mb-1">${b.block}</h4>
                            <p class="text-sm font-medium text-slate-400 flex items-center gap-2">
                                <span class="bg-slate-700 px-2 py-1 rounded text-white">${getVehicleIcon(b.vehicle)} ${b.vehicle}</span>
                            </p>
                        </div>
                        <div class="flex flex-col gap-2 items-end">
                            ${badges}
                        </div>
                    </div>
                    
                    <div class="space-y-2 mt-6">
                        <div class="flex justify-between text-sm">
                            <span class="text-slate-400">Congestion Rate</span>
                            <span class="font-bold ${textColorFull}">${displayOccupancy}%</span>
                        </div>
                        <div class="w-full bg-slate-700/50 rounded-full h-2.5 overflow-hidden">
                            <div class="h-2.5 rounded-full ${barColorClass}" style="width: ${displayOccupancy}%"></div>
                        </div>
                    </div>
                </div>
                `;
                statusGrid.innerHTML += card;
            });
            
        } catch (error) {
            statusGrid.innerHTML = `
            <div class="bg-red-500/10 border border-red-500 text-red-400 p-4 rounded-xl flex items-center gap-3 w-full">
                <span>⚠️</span> Could not connect to the Backend API. Ensure python app.py is running.
            </div>`;
        }
    }

    // =============================================================
    // Module: ML Classifier Execution
    // =============================================================
    async function executeClassifiers(useSystemTime = false) {
        if (!form) return;

        if (useSystemTime) {
            const now = new Date();
            hourSelect.value = now.getHours();
            let day = now.getDay() - 1;
            if (day < 0) day = 6;
            daySelect.value = day;
        }

        resultsContainer.classList.remove('hidden');
        knnResult.innerText = 'Calculating...';
        knnResult.className = 'font-bold text-slate-400 animate-pulse';
        lrResult.innerText = 'Calculating...';
        lrResult.className = 'font-bold text-slate-400 animate-pulse';
        if (uncertaintyFlag) uncertaintyFlag.classList.add('hidden');

        try {
            const response = await fetch(`${API_BASE_URL}/predict`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    hour: parseInt(hourSelect.value),
                    day_of_week: parseInt(daySelect.value),
                    vehicle_type: vehicleSelect.value
                })
            });

            const data = await response.json();

            if (response.ok) {
                
                const formatResult = (resultStr) => {
                    const isRisk = resultStr.includes('Congested') || resultStr.includes('Risk') || resultStr.includes('Over-capacity');
                    return {
                        text: resultStr,
                        class: isRisk ? 'font-bold text-red-500 animate-pulse' : 'font-bold text-emerald-400'
                    };
                };

                const knn = formatResult(data.knn_prediction);
                const lr = formatResult(data.lr_prediction);

                knnResult.innerText = knn.text;
                knnResult.className = knn.class;

                lrResult.innerText = lr.text;
                lrResult.className = lr.class;

                // Show Uncertainty Flag if models disagree
                if (data.uncertainty_flag && uncertaintyFlag) {
                    uncertaintyFlag.classList.remove('hidden');
                }

            } else {
                knnResult.innerText = 'Error';
                knnResult.className = 'font-bold text-red-400';
                lrResult.innerText = data.error || 'Server error';
                lrResult.className = 'font-bold text-red-400 text-sm';
            }

        } catch (error) {
            knnResult.innerText = 'API Offline';
            knnResult.className = 'font-bold text-slate-500';
            lrResult.innerText = 'API Offline';
            lrResult.className = 'font-bold text-slate-500';
        }
    }

    // =============================================================
    // Module: ML Metrics Loader
    // =============================================================
    async function fetchMetrics() {
        try {
            const res = await fetch(`${API_BASE_URL}/api/metrics`);
            if (!res.ok) throw new Error("Metrics not available");
            const data = await res.json();

            const setEl = (id, value) => {
                const el = document.getElementById(id);
                if (el) el.innerText = value;
            };

            setEl('knnF1', data.knn?.f1_score ?? '—');
            setEl('knnPrecision', data.knn?.precision ?? '—');
            setEl('lrF1', data.logistic_regression?.f1_score ?? '—');
            setEl('lrPrecision', data.logistic_regression?.precision ?? '—');
        } catch (error) {
            console.warn('Metrics not loaded:', error.message);
        }
    }

    // =============================================================
    // Module: Gate Access Simulator
    // =============================================================
    async function handleGateAccess(plate) {
        if (!gateResult) return;
        
        gateResult.classList.remove('hidden');
        gateResult.className = 'mt-4 p-4 rounded-xl text-center text-sm font-bold transition-all bg-slate-700/50 text-slate-400 animate-pulse';
        gateResult.innerText = 'Verifying...';

        try {
            const res = await fetch(`${API_BASE_URL}/api/gate_access`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ license_plate: plate })
            });

            const data = await res.json();

            if (data.status === 'GRANTED') {
                gateResult.className = 'mt-4 p-4 rounded-xl text-center text-sm font-bold transition-all bg-emerald-500/20 border border-emerald-500/50 text-emerald-400';
                gateResult.innerHTML = `✅ ACCESS GRANTED<br/><span class="text-xs font-normal text-slate-300">${data.message}</span>`;
            } else {
                gateResult.className = 'mt-4 p-4 rounded-xl text-center text-sm font-bold transition-all bg-red-500/20 border border-red-500/50 text-red-400 animate-pulse';
                gateResult.innerHTML = `🚫 ACCESS DENIED<br/><span class="text-xs font-normal text-slate-300">${data.message}</span>`;
            }
        } catch (error) {
            gateResult.className = 'mt-4 p-4 rounded-xl text-center text-sm font-bold transition-all bg-slate-700/50 text-slate-500';
            gateResult.innerText = 'API Offline';
        }
    }

    // =============================================================
    // Module: 24-Hour Forecast Chart
    // =============================================================
    async function loadForecastChart() {
        const canvas = document.getElementById('forecastChart');
        if (!canvas) return;

        const now = new Date();
        let day = now.getDay() - 1;
        if (day < 0) day = 6;

        try {
            const res = await fetch(`${API_BASE_URL}/api/forecast`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    day_of_week: day,
                    vehicle_type: vehicleSelect ? vehicleSelect.value : 'Car'
                })
            });

            if (!res.ok) throw new Error("Forecast API failed");
            const data = await res.json();

            const labels = data.forecast.map(p => `${p.hour}:00`);
            const values = data.forecast.map(p => p.congestion_probability);

            // Destroy previous chart instance if exists
            if (forecastChart) forecastChart.destroy();

            forecastChart = new Chart(canvas, {
                type: 'line',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Congestion Probability (%)',
                        data: values,
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.1)',
                        borderWidth: 2,
                        fill: true,
                        tension: 0.4,
                        pointBackgroundColor: values.map(v => v > 70 ? '#ef4444' : v > 40 ? '#f59e0b' : '#10b981'),
                        pointRadius: 3,
                        pointHoverRadius: 6
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            labels: { color: '#94a3b8', font: { family: 'Outfit' } }
                        }
                    },
                    scales: {
                        x: {
                            ticks: { color: '#64748b', font: { size: 10 } },
                            grid: { color: 'rgba(100, 116, 139, 0.1)' }
                        },
                        y: {
                            min: 0,
                            max: 100,
                            ticks: { color: '#64748b', callback: v => v + '%' },
                            grid: { color: 'rgba(100, 116, 139, 0.1)' }
                        }
                    }
                }
            });
        } catch (error) {
            console.warn('Forecast chart error:', error.message);
            canvas.parentElement.querySelector('p').innerText = 'Forecast unavailable — ensure backend is running.';
        }
    }

    // =============================================================
    // Module: Live Clock (30-second auto-sync)
    // =============================================================
    function initLiveClock() {
        // Run immediately on page load
        fetchLiveStatus();
        fetchMetrics();
        loadForecastChart();
        
        // Auto-sync every 30 seconds
        setInterval(() => {
            fetchLiveStatus();
        }, 30000);
    }

    // Boot the system
    if (!isAuthPage) {
        initLiveClock();
    }

    // =============================================================
    // Event Bindings
    // =============================================================
    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => {
            fetchLiveStatus();
            loadForecastChart();
        });
    }

    if (form) {
        form.addEventListener('submit', (e) => {
            e.preventDefault();
            executeClassifiers(false);
            loadForecastChart();
        });
    }

    if (gateForm) {
        gateForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const plate = licensePlateInput ? licensePlateInput.value.trim() : '';
            if (plate) {
                handleGateAccess(plate);
            }
        });
    }

    // =============================================================
    // Auth logic & Event bindings
    // =============================================================
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            document.getElementById('loginBtn').innerText = 'Signing in...';
            const email = document.getElementById('email').value.trim();
            const password = document.getElementById('password').value;
            const errorToast = document.getElementById('errorToast');
            
            try {
                const res = await fetch(`${API_BASE_URL}/api/login`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email, password })
                });
                const data = await res.json();
                
                if (res.ok) {
                    localStorage.setItem('letmein_user', JSON.stringify(data.user));
                    window.location.href = data.user.role === 'admin' ? 'admin.html' : 'dashboard.html';
                } else {
                    errorToast.innerText = data.error || 'Login failed';
                    errorToast.classList.remove('hidden');
                    document.getElementById('loginBtn').innerText = 'Sign In';
                }
            } catch (err) {
                errorToast.innerText = 'API offline. Ensure backend is running.';
                errorToast.classList.remove('hidden');
                document.getElementById('loginBtn').innerText = 'Sign In';
            }
        });
    }

    const registerForm = document.getElementById('registerForm');
    if (registerForm) {
        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            document.getElementById('registerBtn').innerText = 'Registering...';
            
            const payload = {
                name: document.getElementById('regName').value.trim(),
                email: document.getElementById('regEmail').value.trim(),
                password: document.getElementById('regPassword').value,
                flat_number: document.getElementById('regFlat').value.trim(),
                license_plate: document.getElementById('regLicense').value.trim()
            };
            
            const errorToast = document.getElementById('registerErrorToast');
            
            try {
                const res = await fetch(`${API_BASE_URL}/api/register`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                const data = await res.json();
                
                if (res.ok) {
                    // Show success modal
                    document.getElementById('successModal').classList.remove('hidden');
                    setTimeout(() => {
                        window.location.href = 'login.html';
                    }, 2500);
                } else {
                    errorToast.innerText = data.error || 'Registration failed';
                    errorToast.classList.remove('hidden');
                    document.getElementById('registerBtn').innerText = 'Register Now';
                }
            } catch (err) {
                errorToast.innerText = 'API offline.';
                errorToast.classList.remove('hidden');
                document.getElementById('registerBtn').innerText = 'Register Now';
            }
        });
    }

    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('letmein_user');
            window.location.href = 'login.html';
        });
    }
});
