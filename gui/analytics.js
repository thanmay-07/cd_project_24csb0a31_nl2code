/**
 * analytics.js
 * Handles Chart.js implementations for Performance and Complexity
 */

let chartYield = null;
let chartStage = null;
let chartHealth = null;
let chartThreshold = null;
let chartAIAccuracy = null;
let chartCategorization = null;

// Datasets
// Datasets
const yieldData = {
    datasets: [
        {
            label: 'Generated Code Lines',
            data: [],
            backgroundColor: '#2563eb',
            borderColor: '#2563eb',
            fill: false,
            tension: 0.4
        },
        {
            label: 'Proposals Requested',
            data: [],
            backgroundColor: '#f59e0b',
            borderColor: '#f59e0b',
            fill: false,
            tension: 0.4
        }
    ]
};

const stagePerfData = {
    labels: ['0_Normal', '1_Grammar', '2_Semantic', '3_Security', '4_Policy', '5_IR', '6_AST', '7_Code', '8_Explain', 'Self_Heal'],
    datasets: [{
        label: 'Latency (ms) per Stage',
        data: [0,0,0,0,0,0,0,0,0,0],
        backgroundColor: '#10b981'
    }]
};

const healthData = {
    labels: ['Approved', 'Blocked', 'Proposals Generated'],
    datasets: [{
        data: [0, 0, 0],
        backgroundColor: ['#10b981', '#ef4444', '#f59e0b']
    }]
};

// Threshold (Complexity vs Blocks/Warnings)
const thresholdData = {
    labels: [],
    datasets: [
        { label: 'Blocked Count', data: [], backgroundColor: '#ef4444' },
        { label: 'Risks / Vulnerabilities', data: [], backgroundColor: '#f59e0b' }
    ]
};

// AI Accuracy vs Prompt Complexity
const aiAccuracyData = {
    labels: [],
    datasets: [
        { label: 'AI Asst. Failure / JSON Fault / Ontology Miss', data: [], backgroundColor: '#ef4444' }
    ]
};

// Categorization logic
const categorizationData = {
    labels: ['Clean/Safe', 'Approved w/ Warnings', 'Ontology Blockage', 'Policy Blockage', 'Semantic/Syntactic Blockage'],
    datasets: [{
        data: [0, 0, 0, 0, 0],
        backgroundColor: ['#10b981', '#fcd34d', '#7630f3', '#ef4444', '#f97316']
    }]
};

function initAnalytics() {
    // 1. Yield Scatter/Line
    const ctxY = document.getElementById('chartComplexityVsYield').getContext('2d');
    chartYield = new Chart(ctxY, {
        type: 'line',
        data: yieldData,
        options: {
            scales: {
                x: { title: { display: true, text: 'NL Prompt Complexity (Word Count)' }, type: 'linear', position: 'bottom' },
                y: { title: { display: true, text: 'Count (Code Lines / Proposals)' }, beginAtZero: true }
            }
        }
    });

    // 2. Stage latency Bar
    const ctxS = document.getElementById('chartStagePerformance').getContext('2d');
    chartStage = new Chart(ctxS, {
        type: 'bar',
        data: stagePerfData,
        options: {
            scales: {
                y: { title: { display: true, text: 'Execution Time (ms)' } }
            }
        }
    });

    // 3. Batch Health Doughnut
    const ctxH = document.getElementById('chartBatchHealth').getContext('2d');
    chartHealth = new Chart(ctxH, {
        type: 'doughnut',
        data: healthData,
        options: {
            maintainAspectRatio: false
        }
    });

    // 4. Threshold Logic Bar
    const ctxT = document.getElementById('chartFailureThreshold').getContext('2d');
    chartThreshold = new Chart(ctxT, {
        type: 'bar',
        data: thresholdData,
        options: { scales: { x: { title: { display: true, text: 'NL Prompt Complexity (Words)' } }, y: { beginAtZero: true } } }
    });

    // 5. AI Accuracy Scatter / Bar
    const ctxA = document.getElementById('chartAIAccuracy').getContext('2d');
    chartAIAccuracy = new Chart(ctxA, {
        type: 'bar',
        data: aiAccuracyData,
        options: { scales: { x: { title: { display: true, text: 'Prompt Length (Words)' } }, y: { beginAtZero: true } } }
    });

    // 6. Detailed Classification Doughnut
    const ctxC = document.getElementById('chartCategorization').getContext('2d');
    chartCategorization = new Chart(ctxC, {
        type: 'doughnut',
        data: categorizationData,
        options: { maintainAspectRatio: false }
    });
}

// Ensure it initializes
window.addEventListener('DOMContentLoaded', () => {
    initAnalytics();
});

// Exposed Function to update from Live Compiler
window.updateAnalyticsFromRun = function(result) {
    if (!result || !result.metrics) return;

    const m = result.metrics;
    
    // 1. Yield update
    chartYield.data.datasets[0].data.push({
        x: m.complexity_words,
        y: m.code_lines
    });
    
    let combinedStr = JSON.stringify(result).toLowerCase();
    let isProposal = (result.ir && result.ir.blocked && combinedStr.includes("unknown")) ? 1 : 0;
    
    chartYield.data.datasets[1].data.push({
        x: m.complexity_words,
        y: isProposal
    });
    
    // Sort array by X for lines to draw correctly
    chartYield.data.datasets[0].data.sort((a,b) => a.x - b.x);
    chartYield.data.datasets[1].data.sort((a,b) => a.x - b.x);
    
    chartYield.update();

    // 2. Stage Perf update (Averages out or just overwrites last run)
    const st = m.stage_times;
    if(st) {
        chartStage.data.datasets[0].data = [
            st["0_normalize"] || 0,
            st["1_grammar"] || 0,
            st["2_semantic"] || 0,
            st["3_security"] || 0,
            st["4_policy"] || 0,
            st["5_ir"] || 0,
            st["6_ast"] || 0,
            st["7_code"] || 0,
            st["8_explain"] || 0,
            st["self_healing"] || 0
        ];
        chartStage.update();
    }

    // Update threshold chart if blocked or risks found
    const blocked = result.ir && result.ir.blocked ? 1 : 0;
    const risk = result.security && result.security.risk_score > 0 ? 1 : 0;
    
    if(blocked > 0 || risk > 0) {
        let label = m.complexity_words + " words";
        let idx = chartThreshold.data.labels.indexOf(label);
        if (idx === -1) {
            chartThreshold.data.labels.push(label);
            chartThreshold.data.datasets[0].data.push(blocked);
            chartThreshold.data.datasets[1].data.push(risk);
        } else {
            chartThreshold.data.datasets[0].data[idx] += blocked;
            chartThreshold.data.datasets[1].data[idx] += risk;
        }
        chartThreshold.update();
    }
};

// Exposed Function to update from Batch / Sample Tests
window.updateAnalyticsFromBatch = function(dataSummary) {
    // dataSummary comes from /api/batch-policy-test or run-all-tests
    if(!dataSummary) return;

    // Update Pie chart
    chartHealth.data.datasets[0].data = [
        dataSummary.passed || 0,
        (dataSummary.blocked || 0) + (dataSummary.failed || 0),
        dataSummary.new_policy_proposals || 0
    ];
    chartHealth.update();

    let clean = 0, warnAllow = 0, blockOnt = 0, blockPol = 0, blockSem = 0;

    // Loop through results to populate Scatter and Threshold
    if(dataSummary.results && dataSummary.results.length > 0) {
        dataSummary.results.forEach(r => {
            let combinedLogs = JSON.stringify(r).toLowerCase();

            // Determine categorizations
            if(r.decision === "APPROVED") { clean++; }
            else if(r.decision === "APPROVED_WITH_WARNINGS") { warnAllow++; }
            else {
                if(combinedLogs.includes("ontology") || combinedLogs.includes("entity") || combinedLogs.includes("unknown") || combinedLogs.includes("json")) {
                    blockOnt++;
                } else if(combinedLogs.includes("semantic") || combinedLogs.includes("syntactic") || combinedLogs.includes("grammar") || combinedLogs.includes("parse") || combinedLogs.includes("type mismatch")) {
                    blockSem++;
                } else {
                    blockPol++;
                }
            }

            if(r.metrics) {
                let wds = r.metrics.complexity_words;
                
                // Line Data Array Updates
                chartYield.data.datasets[0].data.push({ x: wds, y: r.metrics.code_lines });
                
                let isProposalReq = (r.decision === "BLOCKED" && (combinedLogs.includes("unknown") || combinedLogs.includes("proposal"))) ? 1 : 0;
                chartYield.data.datasets[1].data.push({ x: wds, y: isProposalReq });

                // Thresholds
                const blocked = r.blocked ? 1 : (r.decision === "BLOCKED" ? 1 : 0);
                const risk = r.risk_score > 0 ? 1 : 0;
                
                if(blocked > 0 || risk > 0) {
                    let label = wds + " wds";
                    let idx = chartThreshold.data.labels.indexOf(label);
                    if (idx === -1) {
                        chartThreshold.data.labels.push(label);
                        chartThreshold.data.datasets[0].data.push(blocked);
                        chartThreshold.data.datasets[1].data.push(risk);
                    } else {
                        chartThreshold.data.datasets[0].data[idx] += blocked;
                        chartThreshold.data.datasets[1].data[idx] += risk;
                    }
                }

                // AI Accuracy Logic (If semantic/ontology failed or JSON detected fault, map to input words)
                let isAIFail = combinedLogs.includes("ontology") || combinedLogs.includes("unknown expected") || combinedLogs.includes("json");
                if(isAIFail && r.decision !== "APPROVED" && r.decision !== "APPROVED_WITH_WARNINGS") {
                    let lbl2 = wds + " wds";
                    let aidx = chartAIAccuracy.data.labels.indexOf(lbl2);
                    if(aidx === -1) {
                        chartAIAccuracy.data.labels.push(lbl2);
                        chartAIAccuracy.data.datasets[0].data.push(1);
                    } else {
                        chartAIAccuracy.data.datasets[0].data[aidx] += 1;
                    }
                }
            }
        });
        
        chartCategorization.data.datasets[0].data = [clean, warnAllow, blockOnt, blockPol, blockSem];
        chartCategorization.update();
        
        // Ensure points are sorted for smooth line rendering
        chartYield.data.datasets[0].data.sort((a,b) => a.x - b.x);
        chartYield.data.datasets[1].data.sort((a,b) => a.x - b.x);
        chartYield.update();
        
        chartThreshold.update();
        chartAIAccuracy.update();
    }
};
