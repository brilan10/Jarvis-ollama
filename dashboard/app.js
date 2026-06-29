// Global variables for printer details and WebSocket connection
let currentSocket = null;
let printerIp = "";
let printerPort = 80;
let printerHost = ""; // "ip:port"
let printersList = [];
let printStats = {
    state: "standby",
    print_duration: 0,
    progress: 0,
    filename: ""
};

// SVG Progress Ring metrics
const progressCircle = document.getElementById("progress-bar-fill");
const radius = progressCircle.r.baseVal.value;
const circumference = 2 * Math.PI * radius; // Approx 653.45

// Initialize progress bar styles
progressCircle.style.strokeDasharray = `${circumference} ${circumference}`;
progressCircle.style.strokeDashoffset = circumference;

// DOM Elements
const statusDot = document.getElementById("status-dot");
const printerSelect = document.getElementById("printer-select");
const percentText = document.getElementById("percent-text");
const timeLeftText = document.getElementById("time-left");
const etaTimeText = document.getElementById("eta-time");
const filenameText = document.getElementById("filename-text");
const stateBadge = document.getElementById("print-state-badge");

const extruderTempText = document.getElementById("extruder-temp");
const extruderTargetText = document.getElementById("extruder-target");
const extruderBar = document.getElementById("extruder-bar");
const extruderPowerText = document.getElementById("extruder-power");

const bedTempText = document.getElementById("bed-temp");
const bedTargetText = document.getElementById("bed-target");
const bedBar = document.getElementById("bed-bar");
const bedPowerText = document.getElementById("bed-power");

const speedValText = document.getElementById("speed-val");
const heightZText = document.getElementById("height-z");
const speedFactorText = document.getElementById("speed-factor");
const flowFactorText = document.getElementById("flow-factor");
const filamentUsedText = document.getElementById("filament-used");
const timeElapsedText = document.getElementById("time-elapsed");

const btnPause = document.getElementById("btn-pause");
const btnResume = document.getElementById("btn-resume");
const btnCancel = document.getElementById("btn-cancel");
const btnEstop = document.getElementById("btn-estop");

// Set Circular Progress UI
function setProgressUI(percent) {
    percent = Math.min(Math.max(percent, 0), 100);
    const offset = circumference - (percent / 100) * circumference;
    progressCircle.style.strokeDashoffset = offset;
    percentText.textContent = `${Math.round(percent)}%`;
}

// Format Time helper
function formatTime(seconds) {
    if (isNaN(seconds) || seconds < 0 || seconds === Infinity) return "--:--";
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    if (h > 0) {
        return `${h}h ${m.toString().padStart(2, "0")}m`;
    }
    return `${m}m`;
}

// Update print telemetry states
function updateTelemetry(status) {
    // 1. Progress and time stats
    let progressChanged = false;
    let durationChanged = false;

    if (status.virtual_sdcard && status.virtual_sdcard.progress !== undefined) {
        printStats.progress = status.virtual_sdcard.progress; // Float 0 to 1
        progressChanged = true;
    }

    if (status.print_stats) {
        if (status.print_stats.state) {
            const state = status.print_stats.state.toLowerCase();
            printStats.state = state;
            stateBadge.textContent = state.toUpperCase();
            stateBadge.className = `state-badge ${state}`;
            
            // Toggle printer controls
            const isPrinting = (state === "printing");
            const isPaused = (state === "paused");
            btnPause.disabled = !isPrinting;
            btnResume.disabled = !isPaused;
            btnCancel.disabled = !(isPrinting || isPaused);
        }
        if (status.print_stats.print_duration !== undefined) {
            printStats.print_duration = status.print_stats.print_duration;
            durationChanged = true;
        }
        if (status.print_stats.filename !== undefined) {
            printStats.filename = status.print_stats.filename;
            filenameText.textContent = printStats.filename || "Ninguno";
        }
        if (status.print_stats.filament_used !== undefined) {
            filamentUsedText.textContent = (status.print_stats.filament_used / 1000).toFixed(2); // Convert mm to meters
        }
    }

    // Process progress text and time left
    if (progressChanged || durationChanged) {
        const percent = printStats.progress * 100;
        setProgressUI(percent);
        timeElapsedText.textContent = formatTime(printStats.print_duration);

        if (printStats.state === "printing" && printStats.progress > 0.005) {
            const totalEst = printStats.print_duration / printStats.progress;
            const timeLeft = Math.max(0, totalEst - printStats.print_duration);
            timeLeftText.textContent = formatTime(timeLeft);
            
            // ETA
            const etaDate = new Date(Date.now() + timeLeft * 1000);
            etaTimeText.textContent = etaDate.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        } else {
            timeLeftText.textContent = "--:--";
            etaTimeText.textContent = "--:--";
        }
    }

    // 2. Extruder temperatures
    if (status.extruder) {
        if (status.extruder.temperature !== undefined) {
            extruderTempText.textContent = `${status.extruder.temperature.toFixed(1)}°C`;
            const percent = Math.min((status.extruder.temperature / 300) * 100, 100);
            extruderBar.style.width = `${percent}%`;
        }
        if (status.extruder.target !== undefined) {
            extruderTargetText.textContent = `${Math.round(status.extruder.target)}°C`;
        }
        if (status.extruder.power !== undefined) {
            extruderPowerText.textContent = `${Math.round(status.extruder.power * 100)}%`;
        }
    }

    // 3. Bed temperatures
    if (status.heater_bed) {
        if (status.heater_bed.temperature !== undefined) {
            bedTempText.textContent = `${status.heater_bed.temperature.toFixed(1)}°C`;
            const percent = Math.min((status.heater_bed.temperature / 110) * 100, 100);
            bedBar.style.width = `${percent}%`;
        }
        if (status.heater_bed.target !== undefined) {
            bedTargetText.textContent = `${Math.round(status.heater_bed.target)}°C`;
        }
        if (status.heater_bed.power !== undefined) {
            bedPowerText.textContent = `${Math.round(status.heater_bed.power * 100)}%`;
        }
    }

    // 4. Motion / coordinates and factor variables
    if (status.gcode_move) {
        if (status.gcode_move.speed !== undefined) {
            // Speed is in mm/s, factor is percentage
            speedValText.textContent = Math.round(status.gcode_move.speed);
        }
        if (status.gcode_move.speed_factor !== undefined) {
            speedFactorText.textContent = Math.round(status.gcode_move.speed_factor * 100);
        }
        if (status.gcode_move.extrude_factor !== undefined) {
            flowFactorText.textContent = Math.round(status.gcode_move.extrude_factor * 100);
        }
    }

    if (status.toolhead) {
        if (status.toolhead.position !== undefined) {
            // Position coordinates [X, Y, Z, E]
            const z = status.toolhead.position[2];
            heightZText.textContent = z.toFixed(2);
        }
    }
}

// Fetch configured printers from backend
async function fetchPrinters() {
    try {
        const response = await fetch("/api/printer");
        const data = await response.json();
        
        printersList = data.printers || [];
        printerSelect.innerHTML = "";
        
        if (printersList.length === 0) {
            const opt = document.createElement("option");
            opt.textContent = "No se hallaron impresoras";
            printerSelect.appendChild(opt);
            return;
        }

        printersList.forEach(p => {
            const opt = document.createElement("option");
            opt.value = p.print_host;
            opt.textContent = p.name;
            if (data.active_printer && p.name === data.active_printer.name) {
                opt.selected = true;
                printerHost = p.print_host;
            }
            printerSelect.appendChild(opt);
        });

        // If no active selection was set, pick the first one
        if (!printerHost && printersList.length > 0) {
            printerHost = printersList[0].print_host;
        }

        connectToPrinter();
    } catch (e) {
        console.error("Error fetching printer configuration:", e);
        setTimeout(fetchPrinters, 5000);
    }
}

// Establish WebSocket connection with the active printer's Moonraker
function connectToPrinter() {
    if (currentSocket) {
        currentSocket.close();
    }

    if (!printerHost) {
        statusDot.className = "status-indicator-dot disconnected";
        return;
    }

    console.log(`Conectando a Moonraker en: ws://${printerHost}/websocket`);
    statusDot.className = "status-indicator-dot disconnected";

    // Setup WebSocket
    const wsUrl = `ws://${printerHost}/websocket`;
    const socket = new WebSocket(wsUrl);
    currentSocket = socket;

    socket.onopen = () => {
        console.log("Conexión WebSocket establecida con Moonraker.");
        statusDot.className = "status-indicator-dot connected";

        // Subscribe to printer object streams
        const subscribeMsg = {
            jsonrpc: "2.0",
            method: "printer.objects.subscribe",
            params: {
                objects: {
                    print_stats: null,
                    virtual_sdcard: null,
                    extruder: null,
                    heater_bed: null,
                    gcode_move: null,
                    toolhead: null
                }
            },
            id: 1001
        };
        socket.send(JSON.stringify(subscribeMsg));
    };

    socket.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            
            // Subscription response gives initial state of all components
            if (msg.id === 1001 && msg.result && msg.result.status) {
                updateTelemetry(msg.result.status);
            }
            
            // Subscribed objects notifications updates
            if (msg.method === "notify_status_update" && msg.params && msg.params[0]) {
                updateTelemetry(msg.params[0]);
            }
        } catch (e) {
            console.error("Error parsing websocket message:", e);
        }
    };

    socket.onerror = (err) => {
        console.error("Error de WebSocket en Moonraker: ", err);
    };

    socket.onclose = () => {
        console.log("Conexión WebSocket cerrada. Reintentando...");
        statusDot.className = "status-indicator-dot disconnected";
        // Attempt reconnection after 5 seconds if printer selection hasn't changed
        if (currentSocket === socket) {
            setTimeout(connectToPrinter, 5000);
        }
    };
}

// Send control commands to Moonraker
function sendPrinterCommand(method, params = {}) {
    if (!currentSocket || currentSocket.readyState !== WebSocket.OPEN) {
        alert("La impresora no está conectada actualmente.");
        return;
    }

    const payload = {
        jsonrpc: "2.0",
        method: method,
        params: params,
        id: Math.floor(Math.random() * 10000)
    };
    
    currentSocket.send(JSON.stringify(payload));
}

// Event Listeners
printerSelect.addEventListener("change", (e) => {
    printerHost = e.target.value;
    console.log(`Cambiando impresora activa a: ${printerHost}`);
    connectToPrinter();
});

btnPause.addEventListener("click", () => {
    sendPrinterCommand("printer.print.pause");
});

btnResume.addEventListener("click", () => {
    sendPrinterCommand("printer.print.resume");
});

btnCancel.addEventListener("click", () => {
    if (confirm("¿Está seguro de que desea CANCELAR la impresión actual?")) {
        sendPrinterCommand("printer.print.cancel");
    }
});

btnEstop.addEventListener("click", () => {
    if (confirm("⚠️ ¿APLICAR PARADA DE EMERGENCIA? La placa de la impresora se reiniciará inmediatamente.")) {
        sendPrinterCommand("printer.emergency_stop");
    }
});

// Run
fetchPrinters();
