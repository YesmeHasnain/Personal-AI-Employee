#!/usr/bin/env node

/**
 * Email MCP Server - Handles email operations for AI Employee
 * Supports: send, draft, search, list emails via Gmail API
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { google } from "googleapis";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import dotenv from "dotenv";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, "../../../.env") });

const DRY_RUN = (process.env.DRY_RUN || "true").toLowerCase() === "true";
const VAULT_PATH = process.env.VAULT_PATH || "./AI_Employee_Vault";

// Gmail Auth Setup
let gmail = null;

async function initGmail() {
  const credPath = process.env.GMAIL_CREDENTIALS_PATH || "./credentials.json";
  const tokenPath = process.env.GMAIL_TOKEN_PATH || "./token.json";

  if (!fs.existsSync(credPath)) {
    console.error("Gmail credentials not found. Running in demo mode.");
    return null;
  }

  try {
    const credentials = JSON.parse(fs.readFileSync(credPath, "utf-8"));
    const { client_id, client_secret, redirect_uris } =
      credentials.installed || credentials.web;

    const oAuth2Client = new google.auth.OAuth2(
      client_id,
      client_secret,
      redirect_uris?.[0]
    );

    if (fs.existsSync(tokenPath)) {
      const token = JSON.parse(fs.readFileSync(tokenPath, "utf-8"));
      oAuth2Client.setCredentials(token);
    }

    return google.gmail({ version: "v1", auth: oAuth2Client });
  } catch (err) {
    console.error("Gmail init error:", err.message);
    return null;
  }
}

// Audit log helper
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
    action_type: `mcp_email_${action}`,
    actor: "email_mcp",
    ...details,
    result: DRY_RUN ? "dry_run" : "success",
  });

  fs.writeFileSync(logFile, JSON.stringify(logs, null, 2));
}

// MCP Server
const server = new Server(
  { name: "email-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

// List available tools
server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "send_email",
      description:
        "Send an email via Gmail. Requires human approval for new contacts.",
      inputSchema: {
        type: "object",
        properties: {
          to: { type: "string", description: "Recipient email address" },
          subject: { type: "string", description: "Email subject" },
          body: { type: "string", description: "Email body (plain text)" },
          html_body: { type: "string", description: "Email body (HTML, optional)" },
        },
        required: ["to", "subject", "body"],
      },
    },
    {
      name: "draft_email",
      description: "Create a draft email in Gmail without sending.",
      inputSchema: {
        type: "object",
        properties: {
          to: { type: "string", description: "Recipient email" },
          subject: { type: "string", description: "Email subject" },
          body: { type: "string", description: "Email body" },
        },
        required: ["to", "subject", "body"],
      },
    },
    {
      name: "search_emails",
      description: "Search emails in Gmail using a query string.",
      inputSchema: {
        type: "object",
        properties: {
          query: { type: "string", description: "Gmail search query (e.g. 'from:john is:unread')" },
          max_results: { type: "number", description: "Max results to return (default 10)" },
        },
        required: ["query"],
      },
    },
    {
      name: "list_unread",
      description: "List unread emails from inbox.",
      inputSchema: {
        type: "object",
        properties: {
          max_results: { type: "number", description: "Max results (default 10)" },
        },
      },
    },
  ],
}));

// Handle tool calls
server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  switch (name) {
    case "send_email":
      return await handleSendEmail(args);
    case "draft_email":
      return await handleDraftEmail(args);
    case "search_emails":
      return await handleSearchEmails(args);
    case "list_unread":
      return await handleListUnread(args);
    default:
      return { content: [{ type: "text", text: `Unknown tool: ${name}` }] };
  }
});

async function handleSendEmail({ to, subject, body, html_body }) {
  if (DRY_RUN) {
    // Create approval file instead of sending
    const approvalDir = path.resolve(VAULT_PATH, "Pending_Approval");
    if (!fs.existsSync(approvalDir)) fs.mkdirSync(approvalDir, { recursive: true });

    const filename = `EMAIL_SEND_${Date.now()}.md`;
    const content = `---
type: approval_request
action: send_email
to: ${to}
subject: ${subject}
created: ${new Date().toISOString()}
status: pending
---

## Email to Send

**To:** ${to}
**Subject:** ${subject}

### Body
${body}

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
`;
    fs.writeFileSync(path.join(approvalDir, filename), content);
    logAction("send_request", { target: to, parameters: { subject } });

    return {
      content: [
        {
          type: "text",
          text: `[DRY RUN] Email to ${to} queued for approval: ${filename}`,
        },
      ],
    };
  }

  if (!gmail) {
    return { content: [{ type: "text", text: "Gmail not configured" }] };
  }

  try {
    const message = createMessage(to, subject, body, html_body);
    const res = await gmail.users.messages.send({
      userId: "me",
      requestBody: { raw: message },
    });
    logAction("send", { target: to, parameters: { subject, messageId: res.data.id } });
    return {
      content: [{ type: "text", text: `Email sent to ${to}. ID: ${res.data.id}` }],
    };
  } catch (err) {
    return {
      content: [{ type: "text", text: `Failed to send email: ${err.message}` }],
    };
  }
}

async function handleDraftEmail({ to, subject, body }) {
  if (DRY_RUN) {
    logAction("draft", { target: to, parameters: { subject } });
    return {
      content: [{ type: "text", text: `[DRY RUN] Draft created for ${to}: ${subject}` }],
    };
  }

  if (!gmail) {
    return { content: [{ type: "text", text: "Gmail not configured" }] };
  }

  try {
    const message = createMessage(to, subject, body);
    const res = await gmail.users.drafts.create({
      userId: "me",
      requestBody: { message: { raw: message } },
    });
    logAction("draft", { target: to, parameters: { subject, draftId: res.data.id } });
    return {
      content: [{ type: "text", text: `Draft created. ID: ${res.data.id}` }],
    };
  } catch (err) {
    return {
      content: [{ type: "text", text: `Failed to create draft: ${err.message}` }],
    };
  }
}

async function handleSearchEmails({ query, max_results = 10 }) {
  if (!gmail) {
    return {
      content: [{ type: "text", text: "[DEMO] Gmail not configured. No search results." }],
    };
  }

  try {
    const res = await gmail.users.messages.list({
      userId: "me",
      q: query,
      maxResults: max_results,
    });
    const messages = res.data.messages || [];
    const results = [];

    for (const msg of messages.slice(0, 5)) {
      const detail = await gmail.users.messages.get({
        userId: "me",
        id: msg.id,
        format: "metadata",
        metadataHeaders: ["From", "Subject", "Date"],
      });
      const headers = {};
      for (const h of detail.data.payload.headers) {
        headers[h.name] = h.value;
      }
      results.push(
        `- From: ${headers.From || "?"} | Subject: ${headers.Subject || "?"} | Date: ${headers.Date || "?"}`
      );
    }

    return {
      content: [
        {
          type: "text",
          text: `Found ${messages.length} emails:\n${results.join("\n")}`,
        },
      ],
    };
  } catch (err) {
    return {
      content: [{ type: "text", text: `Search failed: ${err.message}` }],
    };
  }
}

async function handleListUnread({ max_results = 10 }) {
  return await handleSearchEmails({ query: "is:unread", max_results });
}

function createMessage(to, subject, body, htmlBody) {
  const lines = [
    `To: ${to}`,
    `Subject: ${subject}`,
    "MIME-Version: 1.0",
  ];

  if (htmlBody) {
    lines.push('Content-Type: text/html; charset="UTF-8"');
    lines.push("");
    lines.push(htmlBody);
  } else {
    lines.push('Content-Type: text/plain; charset="UTF-8"');
    lines.push("");
    lines.push(body);
  }

  const raw = Buffer.from(lines.join("\r\n"))
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
  return raw;
}

// Start server
async function main() {
  gmail = await initGmail();
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("Email MCP server running");
}

main().catch(console.error);
