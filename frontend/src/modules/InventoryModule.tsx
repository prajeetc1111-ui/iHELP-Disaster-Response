import React, { useEffect, useState } from "react";
import { ArrowLeftRight, Building2, PackagePlus, Warehouse as WhIcon } from "lucide-react";
import { api } from "../lib/api";
import type { OrganisationItem, SupplyItemMeta, WarehouseItem } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  refreshToken: number;
  onDataChanged: () => void;
}

export const InventoryModule: React.FC<Props> = ({ refreshToken, onDataChanged }) => {
  const [orgs, setOrgs] = useState<OrganisationItem[]>([]);
  const [warehouses, setWarehouses] = useState<WarehouseItem[]>([]);
  const [items, setItems] = useState<SupplyItemMeta[]>([]);
  const [selectedWhId, setSelectedWhId] = useState<number>(0);
  const [typeFilter, setTypeFilter] = useState<"all" | "consumable" | "reusable">("all");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Transfer form
  const [srcWh, setSrcWh] = useState(0);
  const [dstWh, setDstWh] = useState(0);
  const [xferItem, setXferItem] = useState(0);
  const [xferQty, setXferQty] = useState(50);

  // Add Organisation modal/form
  const [showOrgForm, setShowOrgForm] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [orgCode, setOrgCode] = useState("");
  const [orgType, setOrgType] = useState<"NGO" | "Government" | "UN" | "Medical" | "Military">("NGO");
  const [orgEmail, setOrgEmail] = useState("");
  const [orgHq, setOrgHq] = useState("");

  const loadData = async () => {
    const [o, w, it] = await Promise.all([
      api.get<OrganisationItem[]>("/api/organisations"),
      api.get<WarehouseItem[]>("/api/warehouses"),
      api.get<SupplyItemMeta[]>("/api/items"),
    ]);
    setOrgs(o);
    setWarehouses(w);
    setItems(it);
    if (w.length > 0) {
      if (!selectedWhId || !w.some((x) => x.id === selectedWhId)) setSelectedWhId(w[0].id);
      if (!srcWh) setSrcWh(w[0].id);
      if (!dstWh && w.length > 1) setDstWh(w[1].id);
    }
    if (it.length > 0 && !xferItem) setXferItem(it[0].id);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [refreshToken]);

  const adjustStock = async (whId: number, itemId: number, deltaAvail: number, deltaRes = 0) => {
    setError("");
    try {
      await api.post("/api/inventory/adjust", {
        warehouse_id: whId,
        item_id: itemId,
        delta_available: deltaAvail,
        delta_reserved: deltaRes,
      });
      setNotice(`Updated inventory by ${deltaAvail >= 0 ? "+" : ""}${deltaAvail} units.`);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update inventory");
    }
  };

  const transferStock = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await api.post("/api/inventory/transfer", {
        source_warehouse_id: srcWh,
        target_warehouse_id: dstWh,
        item_id: xferItem,
        quantity: xferQty,
      });
      setNotice(`Transferred ${xferQty} units between warehouses.`);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Transfer failed");
    }
  };

  const createOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.post("/api/organisations", {
        name: orgName,
        short_code: orgCode.toUpperCase(),
        org_type: orgType,
        contact_email: orgEmail || "ops@relief.org",
        phone: "+91-361-2000100",
        headquarters: orgHq || "Regional Hub",
      });
      setOrgName("");
      setOrgCode("");
      setShowOrgForm(false);
      setNotice("Partner organisation registered.");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create organisation");
    }
  };

  const activeWh = warehouses.find((w) => w.id === selectedWhId) || warehouses[0];
  const filteredInv = (activeWh?.inventory || []).filter((inv) => {
    if (typeFilter === "consumable") return inv.is_consumable;
    if (typeFilter === "reusable") return inv.is_reusable;
    return true;
  });

  return (
    <div className="space-y-6">
      {/* Organisations Header */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Participating Organisations &amp; Multi-Agency Inventory</h2>
            <p className="text-xs text-slate-500">
              Manage partner agencies, warehouse stock levels, consumable/reusable items, reservations &amp; inter-depot transfers.
            </p>
          </div>
          <button
            onClick={() => setShowOrgForm((v) => !v)}
            className="px-3.5 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <Building2 className="w-4 h-4" /> Add Organisation
          </button>
        </div>

        {showOrgForm && (
          <form onSubmit={createOrg} className="p-3 rounded-lg bg-slate-50 border border-slate-200 grid grid-cols-1 sm:grid-cols-5 gap-2.5 items-end text-xs">
            <input required value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Organisation Name" className="rounded border border-slate-300 px-2.5 py-1.5 bg-white" />
            <input required value={orgCode} onChange={(e) => setOrgCode(e.target.value)} placeholder="Code (e.g. UNICEF)" className="rounded border border-slate-300 px-2.5 py-1.5 bg-white" />
            <select value={orgType} onChange={(e) => setOrgType(e.target.value as typeof orgType)} className="rounded border border-slate-300 px-2.5 py-1.5 bg-white">
              <option value="NGO">NGO</option>
              <option value="Government">Government</option>
              <option value="UN">UN Agency</option>
              <option value="Medical">Medical</option>
              <option value="Military">Military</option>
            </select>
            <input value={orgEmail} onChange={(e) => setOrgEmail(e.target.value)} placeholder="Contact Email" className="rounded border border-slate-300 px-2.5 py-1.5 bg-white" />
            <button type="submit" className="px-3 py-1.5 rounded bg-blue-600 text-white font-semibold">Save Agency</button>
          </form>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {orgs.map((o) => (
            <div key={o.id} className="p-3 rounded-lg border border-slate-200 bg-slate-50/50">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold px-2 py-0.5 rounded text-white" style={{ backgroundColor: o.color }}>
                  {o.short_code}
                </span>
                <span className="text-[11px] font-medium text-slate-500">{o.org_type}</span>
              </div>
              <div className="font-bold text-sm text-slate-900 mt-1.5">{o.name}</div>
              <div className="text-[11px] text-slate-500 mt-0.5">{o.headquarters}</div>
              <div className="text-[11px] text-slate-600 mt-1">
                Warehouses: <b>{o.warehouse_count}</b> • {o.contact_email}
              </div>
            </div>
          ))}
        </div>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}
      {notice && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">{notice}</div>}

      {/* Warehouse Tabs + Inter-Warehouse Transfer */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2 bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {warehouses.map((w) => (
                <button
                  key={w.id}
                  onClick={() => setSelectedWhId(w.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 ${
                    w.id === activeWh?.id
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  <WhIcon className="w-3.5 h-3.5" /> {w.code} ({w.total_units_available})
                </button>
              ))}
            </div>
            <div className="flex gap-1 text-xs">
              {(["all", "consumable", "reusable"] as const).map((tf) => (
                <button
                  key={tf}
                  onClick={() => setTypeFilter(tf)}
                  className={`px-2.5 py-1 rounded capitalize ${
                    typeFilter === tf ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>

          {activeWh && (
            <>
              <div className="flex items-center justify-between p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <div>
                  <span className="font-bold text-slate-900">{activeWh.name}</span>{" "}
                  <span className="text-slate-500">({activeWh.organisation_name}) • {activeWh.address}</span>
                </div>
                <SeverityBadge value={activeWh.status} />
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-2.5">SKU &amp; Item</th>
                      <th className="py-2 px-2.5">Type</th>
                      <th className="py-2 px-2.5">Available</th>
                      <th className="py-2 px-2.5">Reserved</th>
                      <th className="py-2 px-2.5">In Transit</th>
                      <th className="py-2 px-2.5">Status</th>
                      <th className="py-2 px-2.5">Stock Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredInv.map((inv) => (
                      <tr key={inv.id} className="hover:bg-slate-50">
                        <td className="py-2 px-2.5">
                          <div className="font-semibold text-slate-900">{inv.item_name}</div>
                          <div className="text-[10px] text-slate-400 font-mono">{inv.sku} • {inv.category}</div>
                        </td>
                        <td className="py-2 px-2.5">
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px]">
                            {inv.is_reusable ? "Reusable" : "Consumable"}
                          </span>
                        </td>
                        <td className="py-2 px-2.5 font-bold text-slate-900">{inv.quantity_available} {inv.unit}</td>
                        <td className="py-2 px-2.5 text-amber-700 font-semibold">{inv.quantity_reserved}</td>
                        <td className="py-2 px-2.5 text-sky-700">{inv.quantity_in_transit}</td>
                        <td className="py-2 px-2.5">
                          <SeverityBadge value={inv.low_stock ? "critical" : "operational"} />
                        </td>
                        <td className="py-2 px-2.5">
                          <div className="flex gap-1">
                            <button
                              onClick={() => adjustStock(activeWh.id, inv.item_id, 50, 0)}
                              className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold hover:bg-emerald-100"
                            >
                              +50
                            </button>
                            <button
                              onClick={() => adjustStock(activeWh.id, inv.item_id, 0, 20)}
                              className="px-2 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-700 font-semibold hover:bg-amber-100"
                            >
                              Reserve 20
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>

        {/* Inter-Warehouse Resource Transfer */}
        <form onSubmit={transferStock} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3 h-fit">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-2">
            <ArrowLeftRight className="w-4 h-4 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Inter-Warehouse Resource Transfer</h3>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Source Warehouse</label>
            <select value={srcWh} onChange={(e) => setSrcWh(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs">
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>{w.code} — {w.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Target Warehouse</label>
            <select value={dstWh} onChange={(e) => setDstWh(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs">
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>{w.code} — {w.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Supply Item</label>
            <select value={xferItem} onChange={(e) => setXferItem(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs">
              {items.map((it) => (
                <option key={it.id} value={it.id}>{it.name} ({it.unit})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Quantity to Transfer</label>
            <input type="number" min={1} value={xferQty} onChange={(e) => setXferQty(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
          </div>
          <button
            type="submit"
            className="w-full py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
          >
            <PackagePlus className="w-4 h-4" /> Execute Stock Transfer
          </button>
        </form>
      </div>
    </div>
  );
};
