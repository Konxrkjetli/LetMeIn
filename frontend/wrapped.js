document.addEventListener('DOMContentLoaded', async () => {

    // Fetch Analytics data
    async function fetchWrappedData() {
        try {
            const res = await fetch(`${API_BASE_URL}/api/wrapped`);
            const data = await res.json();

            if (res.ok) {
                document.getElementById('wrapCongested').innerText = data.most_congested_tower;
                document.getElementById('wrapPeak').innerText = data.peak_parking_time;
                document.getElementById('wrapKnn').innerText = data.ml_truth.knn_f1;
                document.getElementById('wrapLogReg').innerText = data.ml_truth.logreg_f1;
            }
        } catch (e) {
            console.error(e);
            document.getElementById('wrapCongested').innerText = "Offline";
            document.getElementById('wrapPeak').innerText = "Offline";
        }
    }

    // Auto load
    if (window.location.pathname.endsWith('wrapped.html')) {
        await fetchWrappedData();

        // Admin PDF Downloader hook
        const urlParams = new URLSearchParams(window.location.search);
        if (urlParams.get('dl') === 'true') {
            // Wait brief moment for animations/fonts to finish mapping
            setTimeout(() => {
                generatePDF();
            }, 1000);
        }

        // Dynamically inject Admin sidebar link if current user is admin crossing over
        const currentUser = JSON.parse(localStorage.getItem('letmein_user') || 'null');
        if (currentUser && currentUser.role === 'admin') {
            const adminNavHTML = `
            <a href="admin.html" class="flex items-center gap-3 text-slate-400 hover:text-indigo-400 px-4 py-3 rounded-lg font-medium transition-colors hover:bg-[#0f172a]">
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"></path></svg>
                Fleet Registry (Admin)
            </a>`;
            document.getElementById('adminNavInject').innerHTML = adminNavHTML;
        }
    }
    
});

function generatePDF() {
    const container = document.getElementById('wrappedContainer');
    
    // Config specific to saving the exact visual state of the wrapped panel cleanly
    var opt = {
        margin:       1,
        filename:     'Society_Wrapped_Report.pdf',
        image:        { type: 'jpeg', quality: 0.98 },
        html2canvas:  { scale: 2, useCORS: true, logging: false },
        jsPDF:        { unit: 'in', format: 'legal', orientation: 'portrait' }
    };

    // Remove the scroll snapping temporarily for clean PDF stitch
    container.classList.remove('h-screen', 'overflow-y-auto', 'snap-y');
    
    html2pdf().set(opt).from(container).save().then(() => {
        // Restore classes
        container.classList.add('h-screen', 'overflow-y-auto', 'snap-y');
        // Return admin back after downloading
        setTimeout(() => {
            window.location.href = "admin.html";
        }, 1000);
    });
}
