# Discovery note: Dellivery NDR rescue pilot

Sources: client brief, kick-off call, 2,000 NDR events, 300 sample conversations, and tests against the TMS sandbox on 23 Dec 2026.

## Users

| User | Needs |
|---|---|
| Customer with a failed delivery | Fix the problem in a few messages, in their own language |
| NDR desk (Fatima, 40 people) | See every conversation and take over any of them |
| Head of last-mile ops (Ritu) | Number of rescued shipments, and cost per rescue |
| TMS team (Karan) | No overload and no duplicate re-attempts |
| Brands and legal | No unapproved promises, no personal data in AI logs, STOP respected |

## Today's process

About 18% of cash-on-delivery shipments fail on the first attempt. Agents call customers from a spreadsheet and reach about 35%, usually after the courier has marked the parcel for return. Each return costs the brand ₹150 to ₹200.

What the 2,000 events show:

| Failure reason | Share | What usually fixes it |
|---|---|---|
| Customer not reachable | 38% | A new slot |
| Address issue | 23% | House number, landmark, checked pincode |
| Future delivery requested | 14% | A new slot |
| Customer refused | 13% | Confirm the return, without arguing |
| COD not ready | 12% | Switch to prepaid |

- 31% of events have no preferred language, and Hinglish is not a listed value. The agent must follow the language the customer writes in.
- About half the events are already second attempts, so speed matters.

## Success metrics

| Metric | Baseline | 4-week target | Measured as |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | Shipments returned ÷ shipments sent |
| Re-attempt success | not provided | above 70% | Delivered ÷ re-attempts booked by the agent |
| Median time to resolve | not provided | under 2 hours | Failed attempt to confirmed outcome |
| Contacted within 30 minutes | not provided | every NDR | First message time − failed attempt time |
| Cost per rescued shipment | not provided | under ₹10 | AI and messaging cost ÷ rescued shipments |

**"Rescued" needs care.** In this pilot it means a fix was confirmed and written to the TMS. The sandbox does not report final deliveries, so RTO rate and re-attempt success can only be measured in a real rollout. Safety counts should stay at zero: duplicate bookings, messages after STOP, and promises of refunds or discounts.

## Scope

**In:** NDR polling, web chat, English, Hindi, Hinglish and Tamil, the five failure reasons, TMS write-back, one reminder, ops console with takeover, settings per brand, and an evaluation on the 300 samples.

**Out:** a real WhatsApp Business number (approval takes longer than the pilot), voice calls, taking payments (the TMS sends the link), courier app changes, and any refund or discount handling.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Webhook or polling? | Polling is the source of truth | Karan said the webhook drops events |
| How are messages understood? | Rules first, Gemini for what rules cannot read | Predictable, and works when Gemini is down |
| What does Gemini see? | Masked text only | Customers type their address into the chat, so masking stored fields alone is not enough |
| When do we write to the TMS? | After the customer confirms, except STOP | STOP takes effect at once |
| Is an address fix enough? | No, we then ask for a slot | In the sandbox, an address update alone left the shipment in NDR with no next attempt |
| No reply? | Remind at 30 minutes, hand to ops 30 minutes later | One reminder was agreed. The timing is our proposal, for Ritu to confirm |

## Risks

| Risk | Response |
|---|---|
| A write succeeds but its response is lost | Retry with the same Idempotency-Key, which the sandbox de-duplicates. A new key creates a second booking |
| 30 requests a minute per key: reading 2,000 events takes over a minute | One shared limiter per key, with capacity reserved for live chats |
| "Day after tomorrow" falls on a Sunday | Offer the nearest valid days and never pick one silently |
| Customer sends a wrong pincode | Check it with the TMS before writing the address |
| Free hosting sleeps when idle | Store all state in Postgres and use a scheduled ping. Not suitable for a real rollout |
| Sample conversations are templated (136 unique scripts in 300) | Treat the score as a minimum check and add our own harder cases |

## Open questions for Dellivery

1. Are the 30-minute reminder and handover times right, and are there quiet hours at night?
2. If the customer asks for prepaid but does not pay, should the re-attempt still go ahead?
3. Who receives a conversation handed over outside desk hours?
