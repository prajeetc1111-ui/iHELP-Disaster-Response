import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Boxes,
  CloudRain,
  Cpu,
  Flame,
  HeartHandshake,
  LayoutDashboard,
  Map as MapIcon,
  Menu,
  MessageSquareText,
  Pause,
  Play,
  RotateCcw,
  Search,
  Sparkles,
  UserCircle2,
  Users,
  X,
} from "lucide-react";
import { api, createWebSocketUrl } from "./lib/api";
import type { AlertItem, DisasterScenario, ModuleId } from "./types";
import { AIDrawer } from "./components/AIDrawer";
import { SeverityBadge } from "./components/SeverityBadge";
import { OverviewModule } from "./modules/OverviewModule";
import { AgentCenterModule } from "./modules/AgentCenterModule";
import { ScenariosModule } from "./modules/ScenariosModule";
import { OptimisationModule } from "./modules/OptimisationModule";
import { LogisticsMapModule } from "./modules/LogisticsMapModule";
import { SocialMediaModule } from "./modules/SocialMediaModule";
import { WeatherModule } from "./modules/WeatherModule";
import { PersonnelModule } from "./modules/PersonnelModule";
import { InventoryModule } from "./modules/InventoryModule";
import { ServicesModule } from "./modules/ServicesModule";
import { ReportsModule } from "./modules/ReportsModule";

const NAV_ITEMS: { id: ModuleId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "overview", label: "Overview Dashboard", icon: LayoutDashboard },
  { id: "agent_center", label: "Agent Command Center", icon: Bot },
  { id: "scenarios", label: "Disaster Scenarios", icon: Flame },
  { id: "optimisation", label: "OR-Tools Optimisation", icon: Cpu },
  { id: "logistics_map", label: "Logistics Map & Fleet", icon: MapIcon },
  { id: "social_media", label: "Social Intelligence", icon: MessageSquareText },
  { id: "weather", label: "Weather Analytics", icon: CloudRain },
  { id: "personnel", label: "Personnel Management", icon: Users },
  { id: "inventory", label: "Orgs & Inventory", icon: Boxes },
  { id: "services", label: "Service Planning", icon: HeartHandshake },
  { id: "reports", label: "Simulation & Reports", icon: BarChart3 },
];

export function App() {
  const [activeModule, setActiveModule] = useState<ModuleId>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [scenarios, setScenarios] = useState<DisasterScenario[]>([]);
  const [scenarioId, setScenarioId] = useState<number>(1);
  const [refreshToken, setRefreshToken] = useState(0);

  const [simRunning, setSimRunning] = useState(false);
  const [simTick, setSimTick] = useState(0);
  const [wsConnected, setWsConnected] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [showAlerts, setShowAlerts] = useState(false);
  const [showAI, setShowAI] = useState(false);
  const [resetting, setResetting] = useState(false);

  const triggerRefresh = () => setRefreshToken((n) => n + 1);

  const loadHeaderData = async () => {
    try {
      const [scs, al, sim] = await Promise.all([
        api.get<DisasterScenario[]>("/api/scenarios"),
        api.get<AlertItem[]>("/api/alerts"),
        api.get<{ running: boolean; tick_count: number }>("/api/simulation/status"),
      ]);
      setScenarios(scs);
      if (scs.length > 0 && !scs.some((s) => s.id === scenarioId)) {
        const active = scs.find((s) => s.status === "active") || scs[0];
        setScenarioId(active.id);
      }
      setAlerts(al);
      setSimRunning(sim.running);
      setSimTick(sim.tick_count);
    } catch {
      // backend starting up
    }
  };

  useEffect(() => {
    loadHeaderData();
  }, [refreshToken]);

  // Real-time WebSocket updates
  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | undefined;

    const connect = () => {
      try {
        ws = new WebSocket(createWebSocketUrl("/ws/live"));
        ws.onopen = () => setWsConnected(true);
        ws.onclose = () => {
          setWsConnected(false);
          reconnectTimer = window.setTimeout(connect, 3000);
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (typeof msg.running === "boolean") setSimRunning(msg.running);
            if (typeof msg.tick === "number") setSimTick(msg.tick);
            if (msg.event === "simulation_tick" || msg.event === "demo_reset" || msg.event === "agent_mission_update") {
              setRefreshToken((n) => n + 1);
            }
          } catch {
            // ignore
          }
        };
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, []);

  const toggleSimulation = async () => {
    if (simRunning) {
      await api.post("/api/simulation/pause");
      setSimRunning(false);
    } else {
      await api.post("/api/simulation/start");
      setSimRunning(true);
    }
  };

  const stepSimulation = async () => {
    await api.post("/api/simulation/step");
    triggerRefresh();
  };

  const resetDemo = async () => {
    setResetting(true);
    try {
      await api.post("/api/simulation/reset-demo");
      setSimRunning(false);
      setSimTick(0);
      setScenarioId(1);
      triggerRefresh();
    } finally {
      setResetting(false);
    }
  };

  const unreadCount = alerts.filter((a) => !a.acknowledged).length;

  const matchedNav = searchQuery.trim()
    ? NAV_ITEMS.filter((n) => n.label.toLowerCase().includes(searchQuery.toLowerCase()))
    : [];

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Persistent Left Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 bg-slate-950 text-slate-200 flex flex-col border-r border-slate-800 transform transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center text-white font-black text-sm shadow">
              iH
            </div>
            <div>
              <div className="font-bold text-white tracking-tight text-sm leading-none">iHELP</div>
              <div className="text-[10px] text-slate-400 mt-0.5">Emergency Logistics</div>
            </div>
          </div>
          <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Demo Mode Pill */}
        <div className="mx-3 mt-3 p-2.5 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-between text-[11px]">
          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
            <span className="text-slate-300 font-medium">DEMO OPS • Tick #{simTick}</span>
          </div>
          <button
            onClick={resetDemo}
            disabled={resetting}
            className="text-sky-400 hover:text-sky-300 flex items-center gap-1 font-semibold"
            title="Reset all demo data"
          >
            <RotateCcw className={`w-3 h-3 ${resetting ? "animate-spin" : ""}`} /> Reset
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeModule === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActiveModule(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-medium transition-colors ${
                  active
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 space-y-2">
          <div className="flex items-center justify-between">
            <span>OR-Tools MILP Solver</span>
            <span className="text-emerald-400 font-semibold">READY</span>
          </div>
          <div className="flex items-center justify-between">
            <span>WebSocket Telemetry</span>
            <span className={wsConnected ? "text-emerald-400 font-semibold" : "text-amber-400 font-semibold"}>
              {wsConnected ? "LIVE" : "RECONNECT"}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Wrapper */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Command Navigation Bar */}
        <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-6 flex items-center justify-between gap-3 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-slate-200 text-slate-600"
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Scenario Selector */}
            <div className="hidden sm:flex items-center gap-2">
              <span className="text-[11px] font-semibold uppercase text-slate-400">Theater:</span>
              <select
                value={scenarioId}
                onChange={(e) => setScenarioId(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-800 max-w-[240px]"
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.status.toUpperCase()})
                  </option>
                ))}
              </select>
            </div>

            {/* Quick Global Search */}
            <div className="relative hidden md:block w-56">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Jump to module..."
                className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              {matchedNav.length > 0 && (
                <div className="absolute left-0 right-0 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg z-40 py-1">
                  {matchedNav.map((m) => (
                    <button
                      key={m.id}
                      onClick={() => {
                        setActiveModule(m.id);
                        setSearchQuery("");
                      }}
                      className="w-full text-left px-3 py-1.5 text-xs hover:bg-blue-50 text-slate-700"
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Right Controls: Simulation, AI Advisor, Alerts, Status, Profile */}
          <div className="flex items-center gap-2">
            <button
              onClick={toggleSimulation}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 ${
                simRunning
                  ? "bg-amber-100 text-amber-800 border border-amber-200"
                  : "bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
              }`}
              title="Start/Pause continuous vehicle & delivery simulation"
            >
              {simRunning ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{simRunning ? "Sim Live" : "Run Sim"}</span>
            </button>

            <button
              onClick={() => setShowAI(true)}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5 text-sky-400" />
              <span className="hidden sm:inline">AI Advisor</span>
            </button>

            {/* Notifications Bell */}
            <div className="relative">
              <button
                onClick={() => setShowAlerts((v) => !v)}
                className="p-2 rounded-lg border border-slate-200 hover:bg-slate-50 relative"
              >
                <Bell className="w-4 h-4 text-slate-600" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-600 text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadCount}
                  </span>
                )}
              </button>
              {showAlerts && (
                <div className="absolute right-0 mt-2 w-80 bg-white border border-slate-200 rounded-xl shadow-xl z-40 p-3 space-y-2 max-h-96 overflow-y-auto">
                  <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="text-xs font-bold text-slate-900">Operational Alerts</span>
                    <button onClick={() => setShowAlerts(false)} className="text-xs text-slate-400">Close</button>
                  </div>
                  {alerts.slice(0, 6).map((a) => (
                    <div key={a.id} className="p-2 rounded-lg bg-slate-50 border border-slate-100 text-xs space-y-1">
                      <div className="flex justify-between">
                        <SeverityBadge value={a.severity} />
                        <span className="text-[10px] text-slate-400">{a.category}</span>
                      </div>
                      <div className="font-semibold text-slate-900">{a.title}</div>
                      <p className="text-[11px] text-slate-600">{a.message}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* System Status & User Profile */}
            <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
              <Activity className="w-3.5 h-3.5" /> System Operational
            </div>
            <div className="flex items-center gap-1.5 pl-2 border-l border-slate-200">
              <UserCircle2 className="w-6 h-6 text-slate-500" />
              <div className="hidden md:block leading-tight">
                <div className="text-xs font-semibold text-slate-800">Ops Commander</div>
                <div className="text-[10px] text-slate-400">Central Dispatch</div>
              </div>
            </div>
          </div>
        </header>

        {/* Active Module Workspace */}
        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          {activeModule === "overview" && (
            <OverviewModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onNavigate={setActiveModule}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "agent_center" && (
            <AgentCenterModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "scenarios" && (
            <ScenariosModule
              activeScenarioId={scenarioId}
              onSelectScenario={(id) => {
                setScenarioId(id);
                triggerRefresh();
              }}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "optimisation" && (
            <OptimisationModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "logistics_map" && (
            <LogisticsMapModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              simRunning={simRunning}
              onToggleSim={toggleSimulation}
              onStepSim={stepSimulation}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "social_media" && (
            <SocialMediaModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "weather" && (
            <WeatherModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "personnel" && (
            <PersonnelModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "inventory" && (
            <InventoryModule
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "services" && (
            <ServicesModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
              onDataChanged={triggerRefresh}
            />
          )}
          {activeModule === "reports" && (
            <ReportsModule
              scenarioId={scenarioId}
              refreshToken={refreshToken}
            />
          )}
        </main>
      </div>

      <AIDrawer open={showAI} onClose={() => setShowAI(false)} scenarioId={scenarioId} />
    </div>
  );
}

export default App;
