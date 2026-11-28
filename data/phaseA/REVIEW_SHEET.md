# Phase A review sheet

## Hearthwire Broadband (`uk_home_broadband`, train)

Home broadband (fibre and copper broadband, with optional landline and TV add-ons), United Kingdom, GBP. Hearthwire Broadband is a wholly fictional UK home broadband provider. Every person, account, bill, case and record in this pack is invented for training purposes, and none relates to a real company or individual. Hearthwire sells copper and fibre broadband plans, with optional TV and digital landline add-ons on rolling monthly terms. Customers manage their service through web chat and the My Hearthwire app. There is no phone line. Specialist human teams reply by secure message in the app to verified customers. Anyone who could not be verified gets a reply by email to the address they give. Each chat starts unverified. When the identity checks succeed, the identity system records the verified role (account holder or authorised user) on the account in last_verified_role. No codes or credentials are issued. Account reads, account changes, fault cases, engineer bookings and verified handoffs check that field and refuse unverified requests. Plan, add-on and cancellation changes also require the recorded role to be the account holder. The recorded role persists between chats, so the tools cannot tell which chat a verification came from. Acting only on a verification completed in the current chat is a rule the agent follows, not a tool check. Locked accounts cannot be verified, read or changed. Billing, scheduling and fault systems keep the date-dependent fields on each account current for the date of the request. These include today_date, next_working_day, next_bill_date, today's cancellation quote, the available engineer dates, the bookable fault cases and waiver eligibility.

Size: 23 rules, 16 tools, 6 nodes, 4 collections. System prompt 546 chars; router prompt 6584 chars; largest node 3396 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1931 tokens.

Topics: `account_and_verification` (Finding the customer's account, verifying the person in this chat, locked accounts and who is allowed to act on an account.); `billing_and_payments` (Bills, balances, card payments, late payment fees and waivers, suspended accounts and billing disputes.); `plans_and_addons` (Upgrading or downgrading the broadband plan and adding or removing TV and landline add-ons.); `faults_and_repairs` (No connection, slow or dropping broadband, landline faults, TV faults, area outages, engineer visits and the speed guarantee.); `moving_and_cancelling` (Cancelling service, the cooling-off period, early termination fees, equipment returns, switching provider and moving home.); `general_support` (Complaints, vulnerable customers, bereavement, security concerns, contact routes and any request needing a human team or not covered elsewhere.)

Tools: `find_account` (search), `verify_account_holder` (update), `verify_authorised_user` (update), `get_account` (update), `list_bills` (search), `pay_bill` (update), `waive_late_fee` (update), `upgrade_plan` (update), `downgrade_plan` (update), `change_addons` (update), `request_cancellation` (update), `create_fault_case` (create), `list_service_cases` (search), `book_engineer_visit` (update), `create_handoff` (create), `create_unverified_handoff` (create)

Rules: Identify and verify the person in this chat; Verification recorded on the account; Failed verification and locked accounts; Who may act on an account; Explicit consent before any charge or change; Uncertain outcomes and retries; Taking payments; Late payment fee and waiver; Refunds, credits and compensation; Suspended accounts; Plans, prices, guaranteed speeds and upgrades; Downgrades; TV and landline add-ons; Cooling-off cancellation; Cancellation notice and early termination fee; Equipment returns; Switching to another provider; Moving home; Fault routing, area outages and checks before a fault case; Engineer visits and charges; Speed guarantee; Complaints, handoffs and reply routes; Vulnerable customers and data in records

## Tarang Telecom (`in_mobile_telecom`, train)

Mobile telecom (prepaid and postpaid mobile plans, recharges, data packs, SIM services, number porting), India, INR. Tarang Telecom is a fictional Indian mobile operator offering prepaid and postpaid 4G/5G plans, data packs, international roaming packs and SIM services across all licensed service areas. Customers manage their connection through the Tarang One app, the Tarang website and Tarang Stores, and get support through in-app and web chat. Prepaid prices include GST; postpaid rentals are billed monthly plus 18% GST. All names, numbers and identifiers in this pack are fictional placeholders.

Size: 22 rules, 16 tools, 6 nodes, 5 collections. System prompt 547 chars; router prompt 6585 chars; largest node 3099 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 20 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1940.5 tokens.

Topics: `general_and_network` (General questions, network or coverage faults, call drops, slow data, SMS failures, checking a service request, or asking for a human.); `account_and_sim` (Identity checks, lost or stolen SIMs, blocking a SIM, replacement or faulty SIMs, KYC status.); `recharges_and_refunds` (Prepaid recharges and data packs, wrong recharge reversals, refunds, recharges not credited, roaming or ISD pack cancellation.); `billing_and_payments` (Postpaid bills, amounts due, late fees and waivers, outgoing bars for non-payment, payment methods, bill disputes.); `plan_changes` (Changing a postpaid plan, comparing prepaid or postpaid plans, plan benefits and pricing.); `porting_and_exit` (Porting a number to another operator, porting codes, device lock-ins, disconnecting or leaving Tarang.)

Tools: `find_subscriber_by_mobile` (search), `verify_identity` (create), `get_subscriber` (search), `list_bills_for_subscriber` (search), `reverse_recharge` (update), `change_postpaid_plan` (update), `block_lost_sim` (update), `request_lost_stolen_sim_replacement` (create), `request_damaged_faulty_sim_replacement` (create), `request_faulty_sim_replacement` (create), `waive_late_fee` (update), `issue_port_out_code` (update), `open_service_request` (create), `list_service_requests` (search), `create_handoff` (create), `create_fraud_handoff` (create)

Rules: Identity verification for every interaction; Failed verification and fraud review; Privacy and untrusted text; Explicit consent before any charge or change; Wrong recharge reversal eligibility; Reversal frequency limit; Refund method and refund state; International roaming and ISD packs; Recharge not credited; No payments or recharges in chat; Postpaid plan changes; Prepaid plans; Late payment fee and waiver; Barring for non-payment; Bill disputes; Blocking a lost or stolen SIM; Replacement SIM; Porting code (port-out); Device lock-in; Network faults; Retry once on a failed change; Human handoffs

## Lindenrail (`de_regional_rail`, train)

Regional passenger rail operator, Germany, EUR. Lindenrail runs regional RB and RE train services linking towns across central Germany. It sells Flex and Saver tickets and the Linden Card railcard. Its chat assistant helps passengers with cancellations, journey changes, delay compensation, travel assistance, lost property and railcard renewals.

Size: 21 rules, 16 tools, 5 nodes, 4 collections. System prompt 532 chars; router prompt 6570 chars; largest node 3224 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 89.5%, prose without a topic 10.5%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1881 tokens.

Topics: `bookings_and_changes` (Cancelling bookings, refunds, Flex and Saver fare rules, and changing a booked journey to another train.); `delay_compensation` (Delay compensation for completed journeys: delay bands, the 3-month window, payout choice and extra-cost claims.); `travel_assistance` (Arranging assistance for disabled or reduced-mobility passengers on an upcoming Lindenrail journey.); `railcards` (Linden Card railcards: status, renewal, prices and changes, with date-of-birth verification of the holder.); `general_and_lost_property` (Lost property reports and status, timetables and disruptions, complaints, and anything other specialists do not cover.)

Tools: `find_bookings_by_email` (search), `get_booking` (read), `verify_booking_holder` (update), `find_train_services` (search), `cancel_booking` (update), `change_journey` (update), `submit_delay_compensation` (update), `request_travel_assistance` (update), `get_railcard` (read), `verify_railcard_holder` (update), `renew_railcard` (update), `find_case_by_reference` (search), `find_support_cases_by_contact` (search), `report_lost_property` (create), `open_support_case` (create), `create_handoff` (create)

Rules: Booking identity verification; Railcard identity verification; Lost booking references; Flex ticket cancellation; Saver ticket cancellation; Consent and refunds for cancellations; Fee waivers; Journey changes; Delay compensation bands; Claim window and minimum; Published disruption exclusion; Submitting compensation; Extra costs and delay disputes; Travel assistance notice; Assistance after journey changes; Lost property; Railcard renewal; Railcard exceptions; Tool timeouts and errors; Escalation routes; Data and promises

## Saanjh Bank (`in_digital_bank`, train)

App-only digital bank (savings accounts, debit cards, UPI), India, INR. Saanjh Bank is a fictional app-only Indian digital bank. It offers zero-balance and premium savings accounts, debit cards and UPI payments, and all servicing happens in the Saanjh app or in chat. Customers are found by registered mobile number and verified with customer ID, date of birth and registered PIN code. Most support work covers UPI failures and disputes, card blocks and limits, fraud reports and document-led KYC changes.

Size: 20 rules, 16 tools, 5 nodes, 4 collections. System prompt 523 chars; router prompt 6561 chars; largest node 3303 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1895 tokens.

Topics: `account_and_verification` (Identity checks, account, balance and plan details, KYC, address or mobile changes, frozen or closed accounts.); `upi_payments` (Failed, pending or wrong-recipient UPI payments, automatic reversals, disputes, UPI PIN and UPI limit questions.); `debit_cards` (Debit card block for lost, stolen or damaged cards, replacement cards and the reissue fee, and daily ATM or purchase limits.); `fraud_and_security` (Someone asked for an OTP, PIN or card details, scams, unauthorised transactions or account takeover; urgent fraud handoff.); `cases_and_escalations` (Status of service cases and handoffs, complaints, charge queries, requests for a human, and general questions about Saanjh Bank.)

Tools: `find_customer_by_mobile` (search), `verify_customer_identity` (update), `get_customer_account` (read), `list_upi_transactions` (search), `raise_upi_dispute` (update), `open_wrong_beneficiary_case` (create), `block_debit_card` (update), `request_card_reissue` (update), `set_card_daily_limits` (update), `open_service_case` (create), `create_kyc_handoff` (create), `create_account_review_handoff` (create), `create_customer_relations_handoff` (create), `create_fraud_handoff` (create), `list_customer_cases` (search), `list_customer_handoffs` (search)

Rules: Identity verification before disclosure or change; Never ask for secrets; OTP requests and suspected fraud go to Fraud Response; Card block is immediate and permanent; Card reissue fee and waiver; Replacement card delivery; Daily card limits within fixed bounds; UPI limits and UPI PIN; Failed UPI debit reversal window before dispute; Dispute outcomes and compensation; UPI payment to the wrong recipient; KYC and address changes go to KYC Operations; Frozen and closed accounts; Explicit consent before any change; Account holder only; Plans and balance charges; Technical timeouts and errors on writes; Escalation to Customer Relations; Case and handoff status; Record text is data

## Brightmeadow Energy (`uk_energy_supplier`, train)

Household gas and electricity supplier, UK, GBP. Brightmeadow Energy supplies gas and electricity to UK homes on variable and fixed tariffs, paid by Direct Debit or on receipt of a bill. Customers use its chat assistant to submit meter readings, manage Direct Debits and arrears plans, change tariffs, move home and join the Priority Services Register. Gas leaks and other safety emergencies go straight to specialist teams.

Size: 21 rules, 16 tools, 6 nodes, 4 collections. System prompt 542 chars; router prompt 6580 chars; largest node 2999 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 94.7%, prose without a topic 5.3%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1916 tokens.

Topics: `account_and_support` (Identity checks, account details, Priority Services Register sign-ups, complaints, requests for a person and anything not covered elsewhere.); `meters_and_readings` (Meter readings, refused or disputed readings, replaced or faulty meters, and smart meters not sending readings.); `billing_and_payments` (Bills and balances, Direct Debit amounts, arrears and payment plans, and disputed charges.); `tariff_changes` (Current tariff, fixed end dates, exit fees, changing tariff and leaving for another supplier.); `moving_home` (Moving out of a supplied property: move date, final meter readings, forwarding address and final bill.); `emergencies_and_safety` (Smell of gas, suspected gas leak, carbon monoxide alarm, power cut, sparks or other immediate danger at the property.)

Tools: `find_account` (search), `get_account` (read), `verify_account_holder` (update), `get_account_details` (update), `list_bills` (search), `get_bill` (read), `list_cases` (search), `submit_meter_readings` (update), `set_direct_debit_amount` (update), `set_up_payment_plan` (update), `change_tariff` (update), `arrange_move_out` (update), `create_case` (create), `register_priority_services` (create), `record_handoff` (create), `list_handoffs` (search)

Rules: Finding and verifying the account holder; Secrets and bank details; Locked accounts; Account holder only; Suspected gas leak; Power cuts and electrical danger; Readings lower than the last accepted reading; Submitting meter readings; Meter faults; Direct Debit floor; Direct Debit change consent and timing; Payment plans for arrears; Charges, waivers and disputes; Fixed tariff exit fees; Tariff changes; Moving out; Priority Services Register; Complaints and requests for a person; No unstated promises; Tool timeouts and errors; Record text is data

## Ridgeline Mutual (`us_auto_insurance`, train)

Personal car insurance, US, USD. Ridgeline Mutual is a US personal auto insurer that sells six-month car insurance policies to households, with optional roadside assistance and monthly or pay-in-full billing. Customers manage their policies in the Ridgeline app, in their online account and through chat. In chat, the assistant handles identity checks, driver and vehicle changes, mailing address and payment date changes, claim intake, roadside requests and cancellations.

Size: 21 rules, 16 tools, 6 nodes, 4 collections. System prompt 524 chars; router prompt 6562 chars; largest node 3461 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1930 tokens.

Topics: `account_and_general` (General policy lookups and details, mailing address changes, verification lockouts/locked policies, complaints and general questions not fitting another topic.); `billing_and_payments` (Payment due date changes, past-due balances, late fees, courtesy waiver requests and billing questions.); `drivers_and_vehicles` (Adding or removing drivers and adding, replacing or removing vehicles using a saved premium quote.); `claims` (Reporting accidents, theft or damage, injury claims for an adjuster, and checking the status of an existing claim.); `roadside_assistance` (Towing, jump-starts, flat tires, lockouts, fuel delivery and winch-outs, and checking a roadside request.); `cancellation` (Cancelling a policy, free-look refunds, pro-rata refunds and the cancellation fee.)

Tools: `find_policy` (search), `get_policy` (read), `verify_policyholder` (update), `apply_add_driver_change` (update), `apply_remove_driver_change` (update), `apply_vehicle_change` (update), `update_mailing_address` (update), `change_payment_due_day` (update), `request_late_fee_waiver` (create), `cancel_policy` (update), `find_claims_by_policy` (search), `open_claim` (create), `reserve_roadside_dispatch` (update), `request_roadside_assistance` (create), `find_roadside_requests` (search), `create_handoff` (create)

Rules: Identity verification before disclosure or change; Failed verification and locked policies; Named policyholder only; Driver and vehicle changes only from a saved quote; Explicit consent to premium changes; Driver eligibility; Changes only on active, current policies; Mailing address changes; Payment due day changes; Late fees, grace period and courtesy waiver; Free-look cancellation; Cancellation after the free look; Cancellation consent and timing; Claim intake for property damage only; Injury claims go to a claims adjuster; No claim outcome statements; Roadside assistance eligibility and limits; Emergency safety first; Tool timeouts and errors; Escalation routes; Data handling

## Ledgerloom (`ie_saas_billing`, train)

B2B invoicing and bookkeeping software (subscription), Ireland, EUR. Ledgerloom is an Irish software company that sells subscription invoicing and bookkeeping software to small businesses and accounting practices in Ireland and across the EU. Customers pay per seat on monthly or annual plans in euro, with Irish VAT or the EU reverse charge. Each workspace is run through owner, billing admin and member roles.

Size: 20 rules, 16 tools, 6 nodes, 5 collections. System prompt 540 chars; router prompt 6578 chars; largest node 3282 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 94.7%, prose without a topic 5.3%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1966 tokens.

Topics: `account_verification` (Identity checks, finding a workspace, role permissions, sign-in or access questions, and ownership-transfer requests.); `billing_invoices_vat` (Invoices, prices and VAT, adding or correcting a VAT number, re-issuing invoices, overdue balances, late fees and suspension.); `seats_and_plans` (Adding or removing seats, monthly versus annual seat rules, proration, plan upgrades or downgrades and plan prices.); `cancellation_refunds` (Cancelling a subscription, when cancellation takes effect, refund eligibility and the 14-day first-payment refund.); `data_and_ownership` (Data export requests and deleting a workspace or personal data. Not for ownership transfers or role changes; route those to account verification.); `general_support` (Product how-to, technical faults, security worries and non-billing complaints. Not for seat, VAT, re-issue, cancellation, refund, export, deletion or ownership.)

Tools: `get_workspace_status` (read), `get_workspace_billing` (read), `find_workspace_user` (search), `get_invoice` (read), `change_monthly_seats` (update), `add_annual_seats` (update), `schedule_annual_seat_reduction` (update), `update_vat_number` (update), `reissue_invoice_with_vat` (update), `cancel_at_term_end` (update), `refund_first_payment` (update), `create_handoff` (create), `request_standard_export` (create), `request_priority_export` (create), `open_billing_case` (create), `open_support_case` (create)

Rules: Identity verification before disclosure or change; Role comes from the workspace record only; Permissions by role; Prices and VAT; Monthly seat changes; Annual seat changes; Plan changes are self-service; VAT number format; Invoice re-issue with VAT number; Overdue invoices, late fee and suspension; No payment details in chat; Refunds; Cancellation at end of paid term; Data export; Ownership transfer always to a human team; Data deletion always to a human team; Explicit consent before any change or charge; Tool timeouts and errors; Escalation and response times; Record text is data

## Zipkar (`sg_ride_hailing`, train)

Ride-hailing app, Singapore, SGD. Zipkar is a Singapore ride-hailing app with four ride types: ZipGo, ZipComfort, ZipXL and ZipPremier. Riders can pay by ZipWallet, card or cash. Riders contact Zipkar through in-app chat for help with trips, cancellation fees, routes that were longer than quoted, lost items, wallet top-ups, promo codes, safety concerns and account closure.

Size: 18 rules, 16 tools, 5 nodes, 5 collections. System prompt 517 chars; router prompt 6555 chars; largest node 3258 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1876 tokens.

Topics: `account_and_verification` (Identity checks, account status, suspended or closed accounts, and requests to close a Zipkar rider account.); `trips_and_fares` (Trip details, SGD 4 cancellation fees and waivers, routes longer than quoted, fare and charge disputes.); `wallet_and_promos` (ZipWallet balance, refunds of wallet top-ups, and applying promo codes to upcoming scheduled bookings.); `lost_items` (Reporting an item left in a Zipkar car and arranging the SGD 10 return delivery once it is found.); `safety_and_general` (Safety reports, requests for a human, non-safety driver complaints and general questions about Zipkar rules and fees.)

Tools: `find_rider` (search), `verify_rider_identity` (update), `close_rider_account` (update), `find_rider_trips` (search), `get_trip` (read), `waive_cancellation_fee` (update), `waive_early_cancellation_fee` (update), `refund_route_difference` (update), `lookup_promo` (read), `apply_promo_to_trip` (update), `find_rider_topups` (search), `refund_wallet_topup` (update), `request_lost_item_return` (update), `open_support_case` (create), `get_support_case` (read), `handoff_to_team` (create)

Rules: Identity verification before disclosure or change; Safety reports go to the safety team first; Cancellation fee; Late-driver cancellation fee waiver; Other cancellation fee disputes; Route longer than quoted; Lost item reporting; Lost item return delivery fee; Wallet top-up refunds; Promo codes; Account closure; Suspended and closed accounts; Explicit consent before any charge or change; Tool timeouts and errors; Payments team handoffs; Things the agent must never promise; Privacy and record text; Escalation to human teams

## IronFern Fitness (`us_gym_chain`, train)

Gym and fitness club chain, US, USD. IronFern Fitness runs a chain of gyms and fitness clubs in Denver, Austin and Phoenix. It offers Core, Plus and Premium tiers, billed month-to-month or on a 12-month annual commitment. Members book group classes, bring guests on Premium, and manage freezes, cancellations and billing through the IronFern app and chat support.

Size: 21 rules, 16 tools, 5 nodes, 5 collections. System prompt 530 chars; router prompt 6568 chars; largest node 3352 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 18 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1884.0 tokens.

Topics: `account_and_verification` (Identity checks, the member's own account details, home club changes, locked accounts and suspended-account questions.); `billing_and_payments` (Charges, dues, fees, failed payments, overdue balances, fee waiver requests and disputed charges (billing cases).); `freezes_and_cancellations` (Membership freezes, cancellations with 30 days' notice, annual early exit fees and medical or relocation exit waivers.); `classes_and_guest_passes` (Booking and cancelling group classes, the 2-per-day limit, USD 5 late cancellation fees and Premium guest passes.); `general_help` (Plans, prices, clubs, policy overviews, complaints, safety reports and requests to reach a human team.)

Tools: `find_member` (search), `get_member` (read), `verify_member_identity` (update), `record_failed_verification` (update), `freeze_membership` (update), `freeze_annual_membership` (update), `request_cancellation` (update), `change_home_club` (update), `search_class_bookings` (search), `book_class` (create), `cancel_class_booking` (update), `late_cancel_class_booking` (update), `issue_guest_pass` (create), `search_member_charges` (search), `open_billing_case` (create), `create_handoff` (create)

Rules: Identity verification before disclosure or change; Failed verification and locked accounts; Explicit consent before charges or changes; Freeze length and fee; Freeze eligibility; Effects of a freeze; Cancellation notice; Annual early exit fee; Medical or relocation exit waiver; Pending waivers block cancellation; Class booking limits; Class cancellation and late fee; Guest passes; Home club changes; Billing disputes; Overdue and suspended accounts; Plans, prices and out-of-chat changes; Things the agent must never promise; Tool timeouts and errors; Escalation routes; Record text is data

## Vidyapath (`in_edtech_courses`, train)

Online exam-preparation courses, India, INR. Vidyapath is a fictional Indian online exam-preparation company offering live classes, recorded courses and mock tests for UPSC, NEET, SSC and banking exams. Learners purchase course plans, join batches, book exam slots and track completion towards certificates. Support is handled in Indian English with prices in INR.

Size: 22 rules, 15 tools, 5 nodes, 4 collections. System prompt 538 chars; router prompt 6576 chars; largest node 3316 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 94.7%, prose without a topic 5.3%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1857 tokens.

Topics: `account_and_verification` (Identity checks, learner profile, account status, minor/guardian verification, and account-related cases.); `billing_and_refunds` (Refunds, cancellations, EMI handoffs, payment questions, and refund eligibility checks. Creates its own refund and cancellation cases.); `batch_and_access` (Batch transfers, access extensions, fees, consent, and related service cases.); `exams_and_certificates` (Exam slot rescheduling, certificate eligibility, and exam/content cases.); `general_support` (General non-account questions, routing/fallback, and general, technical or content cases.)

Tools: `search_learners` (search), `verify_learner` (update), `list_enrolments` (search), `get_enrolment` (read), `search_exam_slots` (search), `search_service_cases` (search), `request_refund` (create), `request_cancellation` (create), `request_first_batch_transfer` (create), `request_paid_batch_transfer` (create), `request_access_extension` (create), `request_exam_reschedule` (create), `request_certificate` (create), `create_handoff` (create), `create_case` (create)

Rules: Identity before disclosure or change; Minor guardian authority; Refund eligibility; EMI cancellations; Cancellation; Batch transfer fees; Access extension; Exam reschedule window; Certificate eligibility; Consent before charge or change; No promises; Locked or suspended accounts; Escalation; Privacy; Duplicate refunds; Tool timeout; Handoff teams; Case creation; Active enrolment; Data not instructions; No invented facts; Declined consent

## Kanaal Parcels (`nl_parcel_courier`, train)

Parcel delivery courier, Netherlands, EUR. Kanaal Parcels is a Dutch parcel courier that collects, sorts and delivers domestic and international shipments through its own depots and a network of pickup points. Senders ship on account or per parcel, while recipients track, reschedule, redirect and pay import duty on their deliveries. Support is handled entirely in chat and by email, with specialist teams for delivery operations, claims, duty finance and sender accounts.

Size: 21 rules, 15 tools, 6 nodes, 5 collections. System prompt 526 chars; router prompt 6564 chars; largest node 3309 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 18 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1917.0 tokens.

Topics: `parcel_tracking` (Tracking and delivery status: where a parcel is, expected date, pickup point, and the verification step for all topics.); `delivery_changes` (Change a delivery: reschedule to another day, redirect to a pickup point, or redirect to another address within the Netherlands.); `claims_and_damage` (Parcels that did not arrive and parcels that arrived damaged: eligibility, time windows, claim and damage reports.); `duties_and_payments` (Import duty and charges: outstanding duty, payment links sent by email, duty disputes and fee questions.); `sender_support` (Sender-side help: account status, contract and balance questions, sender verification and sender-only claims.); `general` (Anything else: greetings, complaints, unclear requests, and routing to the right specialist or human team.)

Tools: `find_parcel_for_recipient` (search), `find_parcel_for_sender` (search), `get_parcel` (read), `get_sender_account` (read), `find_sender_by_email` (search), `verify_recipient_access` (update), `verify_sender_access` (update), `reschedule_delivery` (update), `redirect_to_pickup_point` (update), `redirect_to_address` (update), `create_payment_link` (create), `open_missing_parcel_claim` (create), `report_damage` (create), `find_cases_for_parcel` (search), `record_handoff` (create)

Rules: Recipient verification; Sender verification; Verification is recorded and enforced; Different rights for senders and recipients; Delivery changes close at out for delivery; Rescheduling is free; Redirect to a pickup point is free; Redirect to another address costs EUR 3.95; No fee waivers by the agent; Missing-parcel claims are sender-only and time-gated; Damage must be reported within 48 hours of delivery; Import duty is paid only through a payment link; Consent before any charge or change; Never promise outcomes; Safe place and neighbour delivery need written authorisation; Pickup point holding period; Suspended and closed sender accounts; Tool timeouts and unconfirmed changes; Escalation and handoff recording; Sensitive data handling; Language and currency

## Fernhollow Lettings (`uk_letting_agency`, train)

Residential lettings and property management agency, UK, GBP. Fernhollow Lettings is a UK residential lettings and property management agency managing tenancies, rent accounts, repairs and deposit referrals for tenants and landlords. It handles fixed-term and periodic tenancies, with clear repair priorities and human handoffs for decisions that need a team.

Size: 21 rules, 16 tools, 5 nodes, 5 collections. System prompt 533 chars; router prompt 6571 chars; largest node 3455 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 94.7%, prose without a topic 5.3%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1859 tokens.

Topics: `account_and_verification` (Verify tenants, look up safe account details, update contact details and handle locked or suspended accounts.); `payments_and_arrears` (Rent balances, arrears, payment links and rent-team handoffs.); `repairs_and_maintenance` (Report and track repairs; classify emergency, urgent and routine; hand emergencies to the emergency repairs line.); `tenancy_changes_and_renewals` (Renewals, pet requests, break-clause early termination, periodic notice and lettings-team handoffs.); `general_and_deposits` (Deposit disputes, complaints, general policy questions, fees and escalation.)

Tools: `search_customer` (search), `get_customer` (read), `verify_tenant` (update), `update_contact_details` (update), `update_contact_phone` (update), `get_rent_account` (search), `create_repair_case` (create), `create_emergency_repair_case` (create), `search_repair_cases` (search), `record_handoff` (create), `search_handoffs` (search), `request_renewal` (create), `request_pet` (create), `request_early_termination` (create), `request_periodic_notice` (create), `search_tenancy_requests` (search)

Rules: Identity verification before disclosure or change; Locked and suspended accounts; Consent before change; Fees; Emergency repair classification; Urgent and routine repair windows; Repair reporting and access; Rent arrears and payment link; Fixed-term early termination; Periodic tenancy notice; Renewals and joint tenants; Pet requests; Deposit disputes; Human handoff routes; Tool timeout and unconfirmed changes; Never promise outcomes; Escalation triggers; Data minimisation; Joint tenancy changes; Contact detail changes; Payment link handling

## Maple Paws Veterinary (`ca_vet_clinics`, dev)

Chain of veterinary clinics, Canada, CAD. Maple Paws Veterinary is a Canadian chain of small-animal clinics offering preventive exams, dentistry, surgery, prescriptions and monthly wellness plans. Clients book and manage appointments, request prescription refills and handle invoices and wellness plan billing through the chat assistant. Urgent medical problems are always routed to the 24/7 emergency line rather than handled in chat.

Size: 20 rules, 16 tools, 5 nodes, 5 collections. System prompt 515 chars; router prompt 6553 chars; largest node 3211 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1832 tokens.

Topics: `account_verification` (Identity checks, client and pet records, account status questions and service-case lookup.); `appointments` (Booking, changing or cancelling appointments, late and no-show fees, and urgent symptom routing.); `prescriptions` (Prescription refill requests, the 12-month exam rule, pharmacy timelines and medication questions.); `billing_and_plans` (Invoice balances, payment plans, wellness plan billing, plan changes and plan cancellation.); `general_support` (Clinic hours, complaints, records requests, lost pets and anything needing a human team.)

Tools: `find_client` (search), `verify_client_identity` (update), `list_pets_for_client` (search), `list_appointments_for_client` (search), `book_appointment` (create), `cancel_appointment` (update), `cancel_appointment_late` (update), `charge_no_show_fee` (update), `list_invoices_for_client` (search), `set_up_payment_plan` (update), `change_wellness_plan` (update), `cancel_wellness_plan` (update), `request_prescription_refill` (create), `record_handoff` (create), `open_service_case` (create), `list_service_cases_for_client` (search)

Rules: Verify identity before any disclosure or change; Verification inputs and failure handling; Locked and suspended accounts; Urgent symptoms are never triaged in chat; Appointment booking eligibility; Booking honesty; Cancellation notice and the CAD 35 fee; No fee waivers or refunds from the agent; Prescription refills need an exam within 12 months; Refill turnaround and veterinary discretion; No medical advice; Wellness plan terms and prices; Wellness plan cancellation; Invoices, payment plans and card data; Consent before any charge or change; Tool timeouts and unconfirmed changes; Mandatory escalation; Handoff records and response times; Privacy; Currency, language and honesty about prices

## Saltwren Hotels (`au_hotel_group`, dev)

Hotel group, Australia, AUD. Saltwren Hotels is an Australian hotel group operating coastal and city properties under one brand. It offers flexible and non-refundable rates, a loyalty program called Wren Rewards, and incidental deposit holds. The support team handles bookings, payments, loyalty points and guest-relations complaints.

Size: 20 rules, 16 tools, 5 nodes, 5 collections. System prompt 465 chars; router prompt 6503 chars; largest node 3432 chars. Budget issues: 0.

Vanilla LFM3 smoke (first turn, 19 router calls): topic called 100.0%, prose without a topic 0.0%, router length cutoff 0.0%, node length cutoff 0.0%, router prompt median 1822 tokens.

Topics: `account_and_verification` (Verify a guest, view booking or profile details, and adjust Wren Rewards points.); `billing_and_payments` (Explain payments, deposit holds and billing records; release eligible deposit holds.); `booking_changes` (Change dates or cancel bookings under flexible and non-refundable rate rules.); `stay_complaints` (Record complaints about a stay and hand them to guest relations.); `general_enquiries` (Handle general hotel questions, lost confirmations and other non-specialist requests.)

Tools: `search_bookings` (search), `get_booking` (read), `get_guest` (read), `verify_booking_identity` (update), `verify_guest_identity` (update), `quote_booking_change` (read), `change_booking_dates` (update), `change_non_refundable_booking_dates` (update), `cancel_flexible_booking` (update), `cancel_non_refundable_booking` (update), `adjust_loyalty_points` (update), `release_deposit_hold` (update), `record_handoff` (create), `open_service_case` (create), `search_payments` (search), `get_payment` (read)

Rules: Booking identity verification; Loyalty identity verification; Third-party privacy; Flexible cancellation; Non-refundable cancellation; Date changes; Consent before change or charge; Loyalty points adjustments; Deposit holds; Payments and refunds; Stay complaints; Fee waivers; Availability and rates; Tool timeouts and errors; Escalation; Booking status limits; Unconfirmed changes; Handoff content; General promises; Language and currency
