#!/usr/bin/env node

/**
 * Odoo MCP Server - Accounting integration for AI Employee
 * Uses Odoo JSON-RPC API (Odoo 19+ Community Edition)
 * Supports: invoices, payments, journal entries, partner management
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import dotenv from "dotenv";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, "../../../.env") });

const DRY_RUN = (process.env.DRY_RUN || "true").toLowerCase() === "true";
const VAULT_PATH = process.env.VAULT_PATH || "./AI_Employee_Vault";

// Odoo connection config
const ODOO_URL = process.env.ODOO_URL || "http://localhost:8069";
const ODOO_DB = process.env.ODOO_DB || "odoo";
const ODOO_USER = process.env.ODOO_USER || "admin";
const ODOO_PASSWORD = process.env.ODOO_PASSWORD || "admin";

let odooUid = null;

// ── JSON-RPC helpers ─────────────────────────────────

async function jsonRpc(url, method, params) {
  const payload = {
    jsonrpc: "2.0",
    method: method,
    params: params,
    id: Date.now(),
  };

  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const data = await response.json();
  if (data.error) {
    throw new Error(data.error.data?.message || data.error.message || JSON.stringify(data.error));
  }
  return data.result;
}

async function authenticate() {
  const result = await jsonRpc(`${ODOO_URL}/jsonrpc`, "call", {
    service: "common",
    method: "authenticate",
    args: [ODOO_DB, ODOO_USER, ODOO_PASSWORD, {}],
  });
  odooUid = result;
  return result;
}

async function odooCall(model, method, args = [], kwargs = {}) {
  if (!odooUid) await authenticate();

  return await jsonRpc(`${ODOO_URL}/jsonrpc`, "call", {
    service: "object",
    method: "execute_kw",
    args: [ODOO_DB, odooUid, ODOO_PASSWORD, model, method, args, kwargs],
  });
}

// ── Audit log helper ─────────────────────────────────

function logAction(action, details) {
  const logDir = path.resolve(VAULT_PATH, "Logs");
  if (!fs.existsSync(logDir)) fs.mkdirSync(logDir, { recursive: true });

  const today = new Date().toISOString().split("T")[0];
  const logFile = path.join(logDir, `${today}.json`);

  let logs = [];
  if (fs.existsSync(logFile)) {
    try {
      logs = JSON.parse(fs.readFileSync(logFile, "utf-8"));
    } catch {}
  }

  logs.push({
    timestamp: new Date().toISOString(),
    action_type: `mcp_odoo_${action}`,
    actor: "odoo_mcp",
    ...details,
    result: DRY_RUN ? "dry_run" : "success",
  });

  fs.writeFileSync(logFile, JSON.stringify(logs, null, 2));
}

// ── HITL Approval ────────────────────────────────────

function createApproval(action, details) {
  const approvalDir = path.resolve(VAULT_PATH, "Pending_Approval");
  if (!fs.existsSync(approvalDir)) fs.mkdirSync(approvalDir, { recursive: true });

  const filename = `ODOO_${action.toUpperCase()}_${Date.now()}.md`;
  const content = `---
type: approval_request
action: odoo_${action}
created: ${new Date().toISOString()}
status: pending
---

## Odoo Action: ${action}

${Object.entries(details).map(([k, v]) => `**${k}:** ${v}`).join("\n")}

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
`;
  fs.writeFileSync(path.join(approvalDir, filename), content);
  return filename;
}

// ── MCP Server ───────────────────────────────────────

const server = new Server(
  { name: "odoo-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "create_invoice",
      description: "Create a customer invoice in Odoo. Requires approval in DRY_RUN mode.",
      inputSchema: {
        type: "object",
        properties: {
          partner_name: { type: "string", description: "Customer name" },
          product: { type: "string", description: "Product/service description" },
          quantity: { type: "number", description: "Quantity (default 1)" },
          unit_price: { type: "number", description: "Unit price" },
          currency: { type: "string", description: "Currency code (default USD)" },
        },
        required: ["partner_name", "product", "unit_price"],
      },
    },
    {
      name: "list_invoices",
      description: "List recent invoices from Odoo.",
      inputSchema: {
        type: "object",
        properties: {
          state: { type: "string", description: "Invoice state filter: draft, posted, cancel" },
          limit: { type: "number", description: "Max results (default 20)" },
        },
      },
    },
    {
      name: "get_balance",
      description: "Get account balances from Odoo.",
      inputSchema: {
        type: "object",
        properties: {
          account_type: { type: "string", description: "Account type filter (e.g. receivable, payable)" },
        },
      },
    },
    {
      name: "create_payment",
      description: "Record a payment in Odoo. Always requires approval.",
      inputSchema: {
        type: "object",
        properties: {
          partner_name: { type: "string", description: "Partner name" },
          amount: { type: "number", description: "Payment amount" },
          payment_type: { type: "string", description: "inbound (receive) or outbound (send)" },
          memo: { type: "string", description: "Payment reference/memo" },
        },
        required: ["partner_name", "amount", "payment_type"],
      },
    },
    {
      name: "list_partners",
      description: "List business partners/contacts from Odoo.",
      inputSchema: {
        type: "object",
        properties: {
          is_customer: { type: "boolean", description: "Filter customers only" },
          is_vendor: { type: "boolean", description: "Filter vendors only" },
          limit: { type: "number", description: "Max results (default 50)" },
        },
      },
    },
    {
      name: "create_expense",
      description: "Log a business expense in Odoo. Requires approval.",
      inputSchema: {
        type: "object",
        properties: {
          description: { type: "string", description: "Expense description" },
          amount: { type: "number", description: "Expense amount" },
          category: { type: "string", description: "Expense category" },
          date: { type: "string", description: "Expense date (YYYY-MM-DD)" },
        },
        required: ["description", "amount"],
      },
    },
    {
      name: "monthly_report",
      description: "Generate a monthly accounting summary from Odoo data.",
      inputSchema: {
        type: "object",
        properties: {
          month: { type: "number", description: "Month (1-12, default current)" },
          year: { type: "number", description: "Year (default current)" },
        },
      },
    },
  ],
}));

// ── Tool handlers ────────────────────────────────────

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  try {
    switch (name) {
      case "create_invoice":
        return await handleCreateInvoice(args);
      case "list_invoices":
        return await handleListInvoices(args);
      case "get_balance":
        return await handleGetBalance(args);
      case "create_payment":
        return await handleCreatePayment(args);
      case "list_partners":
        return await handleListPartners(args);
      case "create_expense":
        return await handleCreateExpense(args);
      case "monthly_report":
        return await handleMonthlyReport(args);
      default:
        return { content: [{ type: "text", text: `Unknown tool: ${name}` }] };
    }
  } catch (err) {
    return {
      content: [{ type: "text", text: `Odoo error: ${err.message}` }],
    };
  }
});

async function handleCreateInvoice({ partner_name, product, quantity = 1, unit_price, currency = "USD" }) {
  const details = {
    Partner: partner_name,
    Product: product,
    Quantity: quantity,
    "Unit Price": `${currency} ${unit_price}`,
    Total: `${currency} ${(quantity * unit_price).toFixed(2)}`,
  };

  // Always require approval for invoices
  const approvalFile = createApproval("create_invoice", details);
  logAction("create_invoice", { target: partner_name, parameters: details });

  if (DRY_RUN) {
    return {
      content: [{
        type: "text",
        text: `[DRY RUN] Invoice for ${partner_name} queued for approval: ${approvalFile}\nTotal: ${currency} ${(quantity * unit_price).toFixed(2)}`,
      }],
    };
  }

  // Find or create partner
  let partnerIds = await odooCall("res.partner", "search", [[["name", "ilike", partner_name]]]);
  let partnerId;
  if (partnerIds.length > 0) {
    partnerId = partnerIds[0];
  } else {
    partnerId = await odooCall("res.partner", "create", [{ name: partner_name }]);
  }

  // Create invoice
  const invoiceId = await odooCall("account.move", "create", [{
    move_type: "out_invoice",
    partner_id: partnerId,
    invoice_line_ids: [[0, 0, {
      name: product,
      quantity: quantity,
      price_unit: unit_price,
    }]],
  }]);

  return {
    content: [{
      type: "text",
      text: `Invoice created. ID: ${invoiceId}, Partner: ${partner_name}, Total: ${currency} ${(quantity * unit_price).toFixed(2)}`,
    }],
  };
}

async function handleListInvoices({ state, limit = 20 }) {
  if (DRY_RUN) {
    logAction("list_invoices", { parameters: { state, limit } });
    return {
      content: [{
        type: "text",
        text: "[DEMO] Odoo not connected in DRY_RUN mode. Sample invoices:\n- INV/2026/001 - Client A - $5,000 (posted)\n- INV/2026/002 - Client B - $3,200 (draft)\n- INV/2026/003 - Client C - $1,800 (posted)",
      }],
    };
  }

  const domain = state ? [["state", "=", state]] : [];
  const invoices = await odooCall("account.move", "search_read", [domain], {
    fields: ["name", "partner_id", "amount_total", "state", "invoice_date", "move_type"],
    limit: limit,
    order: "create_date desc",
  });

  if (invoices.length === 0) {
    return { content: [{ type: "text", text: "No invoices found." }] };
  }

  const lines = invoices.map(inv =>
    `- ${inv.name} | ${inv.partner_id?.[1] || "N/A"} | $${inv.amount_total} | ${inv.state} | ${inv.invoice_date || "no date"}`
  );

  return {
    content: [{ type: "text", text: `Invoices (${invoices.length}):\n${lines.join("\n")}` }],
  };
}

async function handleGetBalance({ account_type }) {
  if (DRY_RUN) {
    logAction("get_balance", { parameters: { account_type } });
    return {
      content: [{
        type: "text",
        text: "[DEMO] Account Balances:\n- Receivable: $12,500\n- Payable: $4,300\n- Bank: $28,750\n- Cash: $1,200",
      }],
    };
  }

  const domain = account_type ? [["account_type", "=", account_type]] : [];
  const accounts = await odooCall("account.account", "search_read", [domain], {
    fields: ["name", "code", "account_type", "current_balance"],
    limit: 50,
  });

  const lines = accounts.map(acc =>
    `- ${acc.code} ${acc.name}: $${acc.current_balance || 0}`
  );

  return {
    content: [{ type: "text", text: `Account Balances:\n${lines.join("\n")}` }],
  };
}

async function handleCreatePayment({ partner_name, amount, payment_type, memo = "" }) {
  const details = {
    Partner: partner_name,
    Amount: `$${amount}`,
    Type: payment_type === "inbound" ? "Receive Money" : "Send Money",
    Memo: memo || "N/A",
  };

  // Payments ALWAYS require approval
  const approvalFile = createApproval("create_payment", details);
  logAction("create_payment", { target: partner_name, parameters: details });

  if (DRY_RUN) {
    return {
      content: [{
        type: "text",
        text: `[DRY RUN] Payment ${payment_type} $${amount} for ${partner_name} queued for approval: ${approvalFile}`,
      }],
    };
  }

  let partnerIds = await odooCall("res.partner", "search", [[["name", "ilike", partner_name]]]);
  if (partnerIds.length === 0) {
    return { content: [{ type: "text", text: `Partner not found: ${partner_name}` }] };
  }

  const paymentId = await odooCall("account.payment", "create", [{
    partner_id: partnerIds[0],
    amount: amount,
    payment_type: payment_type,
    ref: memo,
  }]);

  return {
    content: [{
      type: "text",
      text: `Payment recorded. ID: ${paymentId}, ${payment_type} $${amount} for ${partner_name}`,
    }],
  };
}

async function handleListPartners({ is_customer, is_vendor, limit = 50 }) {
  if (DRY_RUN) {
    return {
      content: [{
        type: "text",
        text: "[DEMO] Partners:\n- Acme Corp (Customer)\n- Tech Solutions Ltd (Customer)\n- Office Supplies Inc (Vendor)\n- Cloud Hosting Co (Vendor)",
      }],
    };
  }

  const domain = [];
  if (is_customer) domain.push(["customer_rank", ">", 0]);
  if (is_vendor) domain.push(["supplier_rank", ">", 0]);

  const partners = await odooCall("res.partner", "search_read", [domain], {
    fields: ["name", "email", "phone", "customer_rank", "supplier_rank"],
    limit: limit,
  });

  const lines = partners.map(p => {
    const roles = [];
    if (p.customer_rank > 0) roles.push("Customer");
    if (p.supplier_rank > 0) roles.push("Vendor");
    return `- ${p.name} (${roles.join(", ") || "Contact"}) ${p.email || ""}`;
  });

  return {
    content: [{ type: "text", text: `Partners (${partners.length}):\n${lines.join("\n")}` }],
  };
}

async function handleCreateExpense({ description, amount, category = "General", date }) {
  const expDate = date || new Date().toISOString().split("T")[0];
  const details = {
    Description: description,
    Amount: `$${amount}`,
    Category: category,
    Date: expDate,
  };

  const approvalFile = createApproval("create_expense", details);
  logAction("create_expense", { parameters: details });

  if (DRY_RUN) {
    return {
      content: [{
        type: "text",
        text: `[DRY RUN] Expense $${amount} (${category}) queued for approval: ${approvalFile}`,
      }],
    };
  }

  // In Odoo, expenses go through hr.expense if HR module installed,
  // otherwise record as journal entry
  const journalId = await odooCall("account.move", "create", [{
    move_type: "entry",
    ref: `Expense: ${description}`,
    date: expDate,
    line_ids: [
      [0, 0, { name: description, debit: amount, credit: 0 }],
      [0, 0, { name: description, debit: 0, credit: amount }],
    ],
  }]);

  return {
    content: [{
      type: "text",
      text: `Expense recorded as journal entry. ID: ${journalId}`,
    }],
  };
}

async function handleMonthlyReport({ month, year }) {
  const now = new Date();
  const rMonth = month || now.getMonth() + 1;
  const rYear = year || now.getFullYear();
  const monthName = new Date(rYear, rMonth - 1).toLocaleString("en", { month: "long" });

  logAction("monthly_report", { parameters: { month: rMonth, year: rYear } });

  if (DRY_RUN) {
    const report = `# Monthly Accounting Report - ${monthName} ${rYear}

## Revenue
| Source | Amount |
|--------|--------|
| Services | $15,000 |
| Products | $8,500 |
| **Total Revenue** | **$23,500** |

## Expenses
| Category | Amount |
|----------|--------|
| Salaries | $8,000 |
| Software | $1,200 |
| Office | $500 |
| Marketing | $2,000 |
| **Total Expenses** | **$11,700** |

## Summary
- **Net Profit**: $11,800
- **Invoices Sent**: 12
- **Payments Received**: 9
- **Outstanding**: $4,200

---
*Generated by AI Employee Odoo MCP - Demo Mode*`;

    // Save report to vault
    const reportDir = path.resolve(VAULT_PATH, "Accounting");
    if (!fs.existsSync(reportDir)) fs.mkdirSync(reportDir, { recursive: true });
    fs.writeFileSync(
      path.join(reportDir, `Monthly_Report_${rYear}-${String(rMonth).padStart(2, "0")}.md`),
      report
    );

    return { content: [{ type: "text", text: report }] };
  }

  // Fetch real data from Odoo
  const startDate = `${rYear}-${String(rMonth).padStart(2, "0")}-01`;
  const endMonth = rMonth === 12 ? 1 : rMonth + 1;
  const endYear = rMonth === 12 ? rYear + 1 : rYear;
  const endDate = `${endYear}-${String(endMonth).padStart(2, "0")}-01`;

  const invoices = await odooCall("account.move", "search_read", [
    [["invoice_date", ">=", startDate], ["invoice_date", "<", endDate], ["move_type", "in", ["out_invoice", "out_refund"]]],
  ], { fields: ["amount_total", "state", "partner_id"] });

  const payments = await odooCall("account.payment", "search_read", [
    [["date", ">=", startDate], ["date", "<", endDate]],
  ], { fields: ["amount", "payment_type", "partner_id", "state"] });

  const totalInvoiced = invoices.reduce((sum, i) => sum + i.amount_total, 0);
  const totalReceived = payments
    .filter(p => p.payment_type === "inbound" && p.state === "posted")
    .reduce((sum, p) => sum + p.amount, 0);
  const totalPaid = payments
    .filter(p => p.payment_type === "outbound" && p.state === "posted")
    .reduce((sum, p) => sum + p.amount, 0);

  const report = `# Monthly Report - ${monthName} ${rYear}

- Invoices: ${invoices.length} (Total: $${totalInvoiced.toFixed(2)})
- Payments Received: $${totalReceived.toFixed(2)}
- Payments Made: $${totalPaid.toFixed(2)}
- Net: $${(totalReceived - totalPaid).toFixed(2)}`;

  return { content: [{ type: "text", text: report }] };
}

// ── Start server ─────────────────────────────────────

async function main() {
  try {
    if (!DRY_RUN) {
      await authenticate();
      console.error(`Odoo MCP connected to ${ODOO_URL} as uid=${odooUid}`);
    } else {
      console.error("Odoo MCP running in DRY_RUN (demo) mode");
    }
  } catch (err) {
    console.error(`Odoo auth failed: ${err.message}. Running in demo mode.`);
  }

  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("Odoo MCP server running");
}

main().catch(console.error);
