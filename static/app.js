/* Giao diện hệ thống trích xuất hóa đơn – JavaScript thuần, không cần thư viện ngoài. */
"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  imageFile: null,     // tên file ảnh trên server (kết quả của /api/extract hoặc hóa đơn đã lưu)
  rawText: "",
  confidence: null,
  editingId: null,     // khác null khi đang sửa một hóa đơn đã lưu
  busy: false,
};

// ---------------------------------------------------------------- Tiện ích
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => Math.round(Number(n) || 0).toLocaleString("vi-VN") + " ₫";
const ICON_TRASH = '<svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/></svg>';
const fmtDate = (iso) => (iso ? iso.split("-").reverse().join("/") : "—");

function toast(msg, type = "ok") {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast " + type;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), type === "error" ? 6000 : 3500);
}

// Thông báo lỗi thân thiện cho người dùng; chi tiết kỹ thuật vẫn xem được trong Console (F12)
function friendlyError(msg) {
  if (/nhận dạng|OCR|Paddle|Unimplemented/i.test(msg)) return "Không nhận dạng được ảnh này. Hãy thử ảnh rõ nét hơn hoặc nhập tay.";
  if (/Failed to fetch|NetworkError/i.test(msg)) return "Không kết nối được máy chủ. Hãy kiểm tra ứng dụng còn đang chạy không.";
  return msg;
}

async function api(url, options) {
  const res = await fetch(url, options);
  let data = {};
  try { data = await res.json(); } catch (_) { /* không phải JSON */ }
  if (!res.ok) throw new Error(data.error || `Lỗi máy chủ (${res.status})`);
  return data;
}

// ---------------------------------------------------------------- Tabs
document.querySelectorAll(".tab").forEach((btn) =>
  btn.addEventListener("click", () => showTab(btn.dataset.tab)));

function showTab(name) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tabpane").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  if (name === "history") loadHistory();
}

// ---------------------------------------------------------------- Bảng sản phẩm
function addRow(item = {}) {
  const tr = document.createElement("tr");
  if (item.needs_review) tr.classList.add("review");
  tr.innerHTML = `
    <td><input type="text" class="i-name" value="${esc(item.name)}" placeholder="Tên sản phẩm"></td>
    <td><input type="number" class="i-qty num" min="0" step="any" value="${item.quantity ?? 1}"></td>
    <td><input type="number" class="i-price num" min="0" step="any" value="${item.unit_price ?? 0}"></td>
    <td><input type="number" class="i-amount num" min="0" step="any" value="${item.amount ?? 0}"></td>
    <td><button class="icon-btn" title="Xóa dòng" aria-label="Xóa dòng">${ICON_TRASH}</button></td>`;
  const qty = tr.querySelector(".i-qty"), price = tr.querySelector(".i-price"), amount = tr.querySelector(".i-amount");
  // Khi sửa SL hoặc đơn giá -> tự tính lại thành tiền
  const recalc = () => { amount.value = Math.round((+qty.value || 0) * (+price.value || 0) * 100) / 100; updateSumHint(); };
  qty.addEventListener("input", recalc);
  price.addEventListener("input", recalc);
  amount.addEventListener("input", updateSumHint);
  tr.querySelector(".icon-btn").addEventListener("click", () => { tr.remove(); updateSumHint(); });
  $("itemsBody").appendChild(tr);
}

function readItems() {
  return [...$("itemsBody").querySelectorAll("tr")].map((tr) => ({
    name: tr.querySelector(".i-name").value.trim(),
    quantity: +tr.querySelector(".i-qty").value || 0,
    unit_price: +tr.querySelector(".i-price").value || 0,
    amount: +tr.querySelector(".i-amount").value || 0,
  })).filter((i) => i.name);
}

function updateSumHint() {
  const sum = readItems().reduce((s, i) => s + i.amount, 0);
  const total = +$("total").value || 0;
  const el = $("sumHint");
  if (!sum) { el.textContent = ""; el.className = "hint"; return; }
  if (Math.abs(sum - total) <= Math.max(1, total * 0.01)) {
    el.textContent = `Khớp với tổng các dòng (${money(sum)})`; el.className = "hint ok";
  } else {
    el.textContent = `Tổng các dòng là ${money(sum)} (lệch ${money(total - sum)})`; el.className = "hint warn";
  }
}
$("total").addEventListener("input", updateSumHint);
$("btnAddRow").addEventListener("click", () => addRow({ quantity: 1, unit_price: 0, amount: 0 }));

// ---------------------------------------------------------------- Hiển thị kết quả
function fillForm(data) {
  $("storeName").value = data.store_name || "";
  $("invoiceDate").value = data.invoice_date || "";
  $("total").value = data.total || 0;
  $("itemsBody").innerHTML = "";
  (data.items || []).forEach(addRow);
  state.rawText = data.raw_text || "";
  state.confidence = data.confidence ?? null;
  $("rawText").textContent = state.rawText || "(không có)";

  const w = $("warnings");
  if (data.warnings && data.warnings.length) {
    w.innerHTML = "<b>Lưu ý:</b><ul>" + data.warnings.map((x) => `<li>${esc(x)}</li>`).join("") + "</ul>";
    w.hidden = false;
  } else { w.hidden = true; }

  const cb = $("confBadge");
  if (state.confidence !== null && state.confidence !== undefined) {
    const pct = Math.round(state.confidence * 100);
    cb.textContent = `Độ tin cậy OCR: ${pct}%`;
    cb.className = "badge " + (pct >= 90 ? "good" : pct >= 75 ? "mid" : "bad");
    cb.hidden = false;
  } else { cb.hidden = true; }
  updateSumHint();
}

function setPreview(src) {
  const img = $("preview");
  if (src) { img.src = src; img.hidden = false; $("dropHint").hidden = true; }
  else { img.removeAttribute("src"); img.hidden = true; $("dropHint").hidden = false; }
}

function resetAll() {
  state.imageFile = null; state.editingId = null; state.rawText = ""; state.confidence = null;
  $("fileInput").value = "";
  setPreview(null);
  fillForm({ items: [], total: 0 });
  $("meta").hidden = true;
  $("editBadge").hidden = true;
  $("btnSave").textContent = "Lưu hóa đơn";
}

// ---------------------------------------------------------------- Tải ảnh & OCR
async function handleFile(file) {
  if (!file || state.busy) return;
  if (!file.type.startsWith("image/")) { toast("Vui lòng chọn file ảnh.", "error"); return; }
  if (file.size > 10 * 1024 * 1024) { toast("Ảnh quá lớn (tối đa 10 MB).", "error"); return; }

  const editing = state.editingId;
  setPreview(URL.createObjectURL(file));
  state.busy = true;
  $("loading").hidden = false;
  try {
    const fd = new FormData();
    fd.append("image", file);
    const data = await api("/api/extract", { method: "POST", body: fd });
    state.imageFile = data.image_file;
    fillForm(data);
    $("meta").textContent = `Thời gian xử lý: ${data.processing_time}s • ${data.items.length} sản phẩm được nhận dạng`;
    $("meta").hidden = false;
    toast("Đã trích xuất xong! Hãy kiểm tra lại kết quả trước khi lưu.");
    state.editingId = editing;
  } catch (e) {
    console.error(e);
    toast(friendlyError(e.message), "error");
  } finally {
    state.busy = false;
    $("loading").hidden = true;
  }
}

$("fileInput").addEventListener("change", (e) => handleFile(e.target.files[0]));
const dz = $("dropzone");
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => handleFile(e.dataTransfer.files[0]));
$("btnReset").addEventListener("click", resetAll);

// ---------------------------------------------------------------- Lưu hóa đơn
$("btnSave").addEventListener("click", async () => {
  const payload = {
    store_name: $("storeName").value.trim(),
    invoice_date: $("invoiceDate").value || null,
    total: +$("total").value || 0,
    items: readItems(),
    image_file: state.imageFile,
    raw_text: state.rawText,
    confidence: state.confidence,
  };
  const editing = state.editingId;
  try {
    await api(editing ? `/api/invoices/${editing}` : "/api/invoices", {
      method: editing ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    toast(editing ? "Đã cập nhật hóa đơn." : "Đã lưu hóa đơn vào cơ sở dữ liệu.");
    resetAll();
    showTab("history");
  } catch (e) { toast(e.message, "error"); }
});

// ---------------------------------------------------------------- Lịch sử
function filterParams() {
  const p = new URLSearchParams();
  if ($("fQ").value.trim()) p.set("q", $("fQ").value.trim());
  if ($("fFrom").value) p.set("from", $("fFrom").value);
  if ($("fTo").value) p.set("to", $("fTo").value);
  return p.toString();
}

async function loadHistory() {
  try {
    const data = await api("/api/invoices?" + filterParams());
    $("stCount").textContent = data.summary.count.toLocaleString("vi-VN");
    $("stSum").textContent = money(data.summary.sum_total);
    $("stAvg").textContent = money(data.summary.avg_total);
    $("emptyList").hidden = data.invoices.length > 0;
    $("listBody").innerHTML = data.invoices.map((r) => `
      <tr>
        <td>#${r.id}</td>
        <td>${esc(r.store_name) || "<i>(chưa có tên)</i>"}</td>
        <td>${fmtDate(r.invoice_date)}</td>
        <td class="num">${r.item_count}</td>
        <td class="num"><b>${money(r.total)}</b></td>
        <td class="num">
          <button class="btn" data-act="edit" data-id="${r.id}">Xem / Sửa</button>
          <button class="btn danger" data-act="del" data-id="${r.id}">Xóa</button>
        </td>
      </tr>`).join("");
  } catch (e) { toast(e.message, "error"); }
}

$("listBody").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const id = btn.dataset.id;
  if (btn.dataset.act === "del") {
    if (!confirm(`Xóa hóa đơn #${id}? Thao tác này không thể hoàn tác.`)) return;
    try { await api(`/api/invoices/${id}`, { method: "DELETE" }); toast("Đã xóa hóa đơn."); loadHistory(); }
    catch (err) { toast(err.message, "error"); }
  } else {
    try {
      const inv = await api(`/api/invoices/${id}`);
      resetAll();
      state.editingId = inv.id;
      state.imageFile = inv.image_file;
      setPreview(inv.image_file ? `/uploads/${inv.image_file}` : null);
      fillForm({ ...inv, warnings: [] });
      $("editBadge").textContent = `Đang sửa hóa đơn #${inv.id}`;
      $("editBadge").hidden = false;
      $("btnSave").textContent = "Cập nhật hóa đơn";
      showTab("extract");
    } catch (err) { toast(err.message, "error"); }
  }
});

$("btnFilter").addEventListener("click", loadHistory);
$("fQ").addEventListener("keydown", (e) => { if (e.key === "Enter") loadHistory(); });
$("btnExport").addEventListener("click", () => { window.location.href = "/api/export.xlsx?" + filterParams(); });

// ---------------------------------------------------------------- Khởi động
resetAll();
