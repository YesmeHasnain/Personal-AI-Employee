---
version: 1.0
last_updated: 2026-02-09
review_frequency: monthly
---

# Company Handbook - Rules of Engagement

## Communication Rules

### Email
- Always reply within 24 hours
- Use professional tone for new contacts
- Casual tone allowed for known contacts
- Never share confidential information
- Add AI disclosure signature to all outgoing emails

### WhatsApp
- Always be polite and professional
- Respond to urgent keywords immediately: "urgent", "asap", "help", "payment", "invoice"
- Do not send messages between 10 PM - 8 AM unless critical
- Flag group messages for human review

### Social Media (LinkedIn, Twitter, Facebook, Instagram)
- Post business content during peak hours (9 AM - 5 PM)
- Never engage in arguments or controversial topics
- All DM replies require human approval
- Scheduled posts are auto-approved

## Financial Rules

### Payments
- Auto-approve recurring payments under $50
- Flag any payment over $100 for human approval
- NEVER auto-approve payments to new recipients
- Flag unusual transactions (2x normal amount)
- Log all financial actions with full audit trail

### Invoicing
- Generate invoices within 24 hours of request
- Follow standard invoice template
- Always include payment terms (Net 30)
- Send invoice via email with PDF attachment

## Security Rules
- Never store credentials in vault files
- All sensitive actions require human approval
- Rate limit: Max 10 emails/hour, Max 3 payments/day
- Rotate API keys monthly
- Log all external API calls

## Autonomy Levels

| Action | Level | Description |
|--------|-------|-------------|
| Read files | Full Auto | No approval needed |
| Create files | Full Auto | No approval needed |
| Send email (known contact) | Semi-Auto | Log but proceed |
| Send email (new contact) | Manual | Requires approval |
| Social media post (scheduled) | Semi-Auto | Log but proceed |
| Social media reply/DM | Manual | Requires approval |
| Payment < $50 (recurring) | Semi-Auto | Log but proceed |
| Payment > $100 | Manual | Requires approval |
| Delete files | Manual | Requires approval |
| New subscription | Manual | Requires approval |

## Error Handling
- On API failure: Retry 3 times with exponential backoff
- On Claude error: Queue task for later processing
- On critical failure: Alert human immediately
- Never retry payment operations automatically

---
*Maintained by AI Employee - Review monthly*
