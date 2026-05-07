/**
 * Main JavaScript for Milk Society Application
 */

document.addEventListener('DOMContentLoaded', function() {
    // 1. Toast auto-dismiss
    const flashMessages = document.querySelectorAll('.flash-message');
    flashMessages.forEach(msg => {
        setTimeout(() => {
            msg.style.opacity = '0';
            setTimeout(() => msg.remove(), 500);
        }, 3000);
    });

    // 2. Dashboard Charts (if on dashboard)
    if (document.getElementById('trendChart')) {
        initDashboardCharts();
    }

    // 3. Collection Calculator (Add Collection Page)
    initCollectionCalculator();

    // 4. Bulk Add Rows
    initBulkAdd();

    // 5. Shift Toggle (Morning/Evening selection)
    initShiftToggle();
});

/**
 * Initialize Shift Toggle for collection forms
 */
function initShiftToggle() {
    const shiftToggle = document.getElementById('shiftToggle');
    if (!shiftToggle) return;

    const buttons = shiftToggle.querySelectorAll('.shift-btn');
    const shiftInput = document.getElementById('shiftInput');

    buttons.forEach(btn => {
        btn.addEventListener('click', function() {
            // Remove active styles from all buttons
            buttons.forEach(b => {
                b.classList.remove('bg-white', 'text-emerald-600', 'shadow-sm');
                b.classList.add('text-gray-500');
            });
            // Add active style to clicked button
            this.classList.remove('text-gray-500');
            this.classList.add('bg-white', 'text-emerald-600', 'shadow-sm');
            // Update hidden input
            shiftInput.value = this.dataset.shift;
        });
    });
}

/**
 * Initialize Dashboard Charts using Chart.js
 */
async function initDashboardCharts() {
    try {
        const response = await fetch('/api/dashboard-stats');
        const data = await response.json();

        // Update Stat Cards
        const todayLiters = data.today.total_liters || 0;
        const yesterdayLiters = data.yesterday_liters || 0;
        document.getElementById('todayLiters').textContent = todayLiters.toFixed(1);
        document.getElementById('yesterdayLiters').textContent = yesterdayLiters.toFixed(1);
        
        // Liters change indicator
        const litersChangeEl = document.getElementById('litersChange');
        if (yesterdayLiters > 0) {
            const change = ((todayLiters - yesterdayLiters) / yesterdayLiters) * 100;
            litersChangeEl.textContent = (change >= 0 ? '+' : '') + change.toFixed(1) + '%';
            litersChangeEl.className = `text-xs font-semibold px-2 py-1 rounded-full ${change >= 0 ? 'bg-green-50 text-green-500' : 'bg-red-50 text-red-500'}`;
        } else {
            litersChangeEl.textContent = 'New';
            litersChangeEl.className = 'text-xs font-semibold px-2 py-1 rounded-full bg-blue-50 text-blue-500';
        }

        document.getElementById('todayFarmers').textContent = data.today.count || 0;
        document.getElementById('activeFarmers').textContent = data.active_farmers_count || 0;
        
        document.getElementById('todayAvgFat').textContent = data.today.avg_fat ? data.today.avg_fat.toFixed(2) + '%' : '0%';

        const monthTotal = data.month.total_amount || 0;
        const lastMonthTotal = data.last_month_amount || 0;
        document.getElementById('monthTotal').textContent = '₹' + monthTotal.toLocaleString(undefined, {minimumFractionDigits: 2});
        document.getElementById('lastMonthTotal').textContent = lastMonthTotal.toLocaleString();

        // Amount change indicator
        const amountChangeEl = document.getElementById('amountChange');
        if (lastMonthTotal > 0) {
            const change = ((monthTotal - lastMonthTotal) / lastMonthTotal) * 100;
            amountChangeEl.textContent = (change >= 0 ? '+' : '') + change.toFixed(1) + '%';
            amountChangeEl.className = `text-xs font-semibold px-2 py-1 rounded-full ${change >= 0 ? 'bg-green-50 text-green-500' : 'bg-red-50 text-red-500'}`;
        } else {
            amountChangeEl.textContent = 'New';
            amountChangeEl.className = 'text-xs font-semibold px-2 py-1 rounded-full bg-blue-50 text-blue-500';
        }

        // Trend Chart (Line)
        const trendCtx = document.getElementById('trendChart').getContext('2d');
        new Chart(trendCtx, {
            type: 'line',
            data: {
                labels: data.trend.map(t => {
                    const d = new Date(t._id);
                    return d.toLocaleDateString(undefined, {day: 'numeric', month: 'short'});
                }),
                datasets: [{
                    label: 'Daily Collection (Liters)',
                    data: data.trend.map(t => t.total_liters),
                    borderColor: '#10B981',
                    backgroundColor: 'rgba(16, 185, 129, 0.1)',
                    fill: true,
                    tension: 0.4,
                    pointBackgroundColor: '#10B981',
                    pointRadius: 4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { 
                    legend: { display: false },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            label: function(context) {
                                return context.parsed.y.toFixed(1) + ' Liters';
                            }
                        }
                    }
                },
                scales: {
                    y: { 
                        beginAtZero: true,
                        grid: { color: '#f3f4f6' },
                        title: { display: true, text: 'Liters' }
                    },
                    x: { 
                        grid: { display: false }
                    }
                }
            }
        });

    } catch (error) {
        console.error('Error loading dashboard stats:', error);
    }
}

/**
 * Handle auto-calculation for single collection form
 */
function initCollectionCalculator() {
    const qtyInput = document.getElementById('quantity');
    const fatInput = document.getElementById('fat');
    const snfInput = document.getElementById('snf');
    
    if (!qtyInput || !fatInput || !snfInput) return;

    const inputs = [qtyInput, fatInput, snfInput];
    inputs.forEach(input => {
        input.addEventListener('input', calculateFields);
    });

    async function calculateFields() {
        const qty = parseFloat(qtyInput.value) || 0;
        const fat = parseFloat(fatInput.value) || 0;
        const snf = parseFloat(snfInput.value) || 0;

        // Simplified frontend calculation logic matching backend slabs
        let grade = 'D';
        let rate = 25.0;

        if (fat >= 4.5) { grade = 'A+'; rate = 42.0; }
        else if (fat >= 4.0) { grade = 'A'; rate = 38.0; }
        else if (fat >= 3.5) { grade = 'B'; rate = 34.0; }
        else if (fat >= 3.0) { grade = 'C'; rate = 30.0; }

        document.getElementById('calcGrade').textContent = grade;
        document.getElementById('calcRate').textContent = '₹' + rate.toFixed(2);
        document.getElementById('calcAmount').textContent = '₹' + (qty * rate).toFixed(2);
    }
}

/**
 * Handle dynamic rows in Bulk Add page
 */
function initBulkAdd() {
    const addRowBtn = document.getElementById('addRowBtn');
    const bulkTableBody = document.getElementById('bulkTableBody');
    if (!addRowBtn || !bulkTableBody) return;

    addRowBtn.addEventListener('click', () => {
        const firstRow = bulkTableBody.querySelector('tr');
        const newRow = firstRow.cloneNode(true);
        
        // Clear values in new row
        newRow.querySelectorAll('input').forEach(input => input.value = '');
        newRow.querySelectorAll('select').forEach(select => select.selectedIndex = 0);
        newRow.querySelector('.row-grade').textContent = '-';
        newRow.querySelector('.row-rate').textContent = '₹0.00';
        newRow.querySelector('.row-amount').textContent = '₹0.00';
        
        // Add delete functionality
        newRow.querySelector('.remove-row').addEventListener('click', function() {
            if (bulkTableBody.querySelectorAll('tr').length > 1) {
                this.closest('tr').remove();
                updateBulkSummary();
            }
        });

        bulkTableBody.appendChild(newRow);
        attachRowListeners(newRow);
    });

    // Initial row listeners
    bulkTableBody.querySelectorAll('tr').forEach(attachRowListeners);

    function attachRowListeners(row) {
        const inputs = row.querySelectorAll('input');
        inputs.forEach(input => {
            input.addEventListener('input', () => {
                calculateRow(row);
                updateBulkSummary();
            });
        });
    }

    function calculateRow(row) {
        const qty = parseFloat(row.querySelector('input[name="quantity_row[]"]').value) || 0;
        const fat = parseFloat(row.querySelector('input[name="fat_row[]"]').value) || 0;

        let grade = 'D';
        let rate = 25.0;

        if (fat >= 4.5) { grade = 'A+'; rate = 42.0; }
        else if (fat >= 4.0) { grade = 'A'; rate = 38.0; }
        else if (fat >= 3.5) { grade = 'B'; rate = 34.0; }
        else if (fat >= 3.0) { grade = 'C'; rate = 30.0; }

        row.querySelector('.row-grade').textContent = grade;
        row.querySelector('.row-rate').textContent = '₹' + rate.toFixed(2);
        row.querySelector('.row-amount').textContent = '₹' + (qty * rate).toFixed(2);
        row.querySelector('.row-amount-val').value = (qty * rate).toFixed(2);
    }

    function updateBulkSummary() {
        let totalLiters = 0;
        let totalAmount = 0;
        const rows = bulkTableBody.querySelectorAll('tr');

        rows.forEach(row => {
            const qty = parseFloat(row.querySelector('input[name="quantity_row[]"]').value) || 0;
            const amount = parseFloat(row.querySelector('.row-amount-val').value) || 0;
            totalLiters += qty;
            totalAmount += amount;
        });

        document.getElementById('totalLitersSummary').textContent = totalLiters.toFixed(1) + ' L';
        document.getElementById('totalAmountSummary').textContent = '₹' + totalAmount.toFixed(2);
        document.getElementById('totalEntriesSummary').textContent = rows.length;
    }
}
