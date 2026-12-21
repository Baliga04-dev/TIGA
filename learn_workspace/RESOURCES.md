# Curriculum map

Twelve tracks. Each ends in one project worth showing a client, and points at real Tiga code. `Week` marks the
first month: a website, its enquiry form, a mobile app and a website checkup. The Learn page's Tracks tab reads
this file (`tiga/learn.py`; format in docs/adr/0008), so keep the `Key: value` lines.

Lists come from [awesome](https://github.com/sindresorhus/awesome) and projects lean on
[build-your-own-x](https://github.com/codecrafters-io/build-your-own-x): link to both, never copy them.

## 1. The network path
Covers: DNS, TCP, TLS, HTTP, proxies, CORS, how a click reaches FastAPI
Lesson: 01-network-path
Build: A tiny web server in Python that serves one of your demo shop sites to your browser
Shows: You can explain domains, hosting and the padlock to a shop owner in plain words
Guide: [Let's Build A Web Server](https://ruslanspivak.com/lsbaws-part1/)
Section: [Web Server](https://github.com/codecrafters-io/build-your-own-x#build-your-own-web-server)
Lists: [Cloudflare](https://github.com/irazasyed/awesome-cloudflare), [Web performance](https://github.com/davidsonfellipe/awesome-wpo)

## 2. Databases from the ground up
Covers: tables, keys, transactions, idempotency, WAL, indexes
Code: tiga/store.py
Lesson: 02-databases
Build: A small key-value database that still has every booking after you kill it halfway through a write
Shows: A shop's orders and bookings are safe with you
Guide: [DBDB: Dog Bed Database](https://aosabook.org/en/500L/dbdb-dog-bed-database.html)
Section: [Database](https://github.com/codecrafters-io/build-your-own-x#build-your-own-database)
Lists: [PostgreSQL](https://github.com/dhamaniasad/awesome-postgres), [Database tools](https://github.com/mgramin/awesome-db-tools)

## 3. Python and asyncio
Covers: event loop, `to_thread`, dependency injection
Code: tiga/mailer.py, tiga/jobs.py
Build: A Telegram bot that answers a shop's opening hours and passes each enquiry to the owner
Shows: An extra you can offer with a website
Guide: [Create a Telegram bot using Python](https://www.freecodecamp.org/news/how-to-create-a-telegram-bot-using-python/)
Section: [Bot](https://github.com/codecrafters-io/build-your-own-x#build-your-own-bot)
Lists: [Python](https://github.com/vinta/awesome-python), [Asyncio](https://github.com/timofurrer/awesome-asyncio)

## 4. HTTP APIs with FastAPI
Covers: validation, errors, status codes, security headers
Code: tiga/main.py, tiga/outreach_api.py
Week: 2
Build: The enquiry form behind your week 1 website: it checks the details, saves them and shows the owner a list
Shows: A website that brings in customers, not only a page to look at
Guide: [Web application from scratch](https://defn.io/2018/02/25/web-app-from-scratch-01/)
Section: [Web Server](https://github.com/codecrafters-io/build-your-own-x#build-your-own-web-server)
Lists: [FastAPI](https://github.com/mjhea0/awesome-fastapi), [Python](https://github.com/vinta/awesome-python)

## 5. React, TypeScript and state
Covers: components, effects, data loading, accessibility
Code: frontend/src/pages
Week: 1
Build: A website for one kind of shop you want as a client, fast and easy to use on a phone, live at a link you can send
Shows: The first piece in your portfolio, and the thing you sell
Guide: [Build your own React](https://pomb.us/build-your-own-react/)
Section: [Front-end Framework / Library](https://github.com/codecrafters-io/build-your-own-x#build-your-own-front-end-framework--library)
Lists: [Web design](https://github.com/nicolesaidy/awesome-web-design), [React](https://github.com/enaqx/awesome-react), [Accessibility](https://github.com/brunopulis/awesome-a11y)

## 6. Testing
Covers: pytest, fakes vs mocks, Vitest, Playwright, TDD
Code: tiga/tests, frontend/e2e
Week: 4
Build: A website checkup that opens a site at phone size, tries its links and form, and writes a one-page report
Shows: Proof that your own sites work, and a free report to start a conversation with a shop
Guide: [Playwright for Python](https://playwright.dev/python/docs/intro)
Section: [Uncategorized (link checker, test framework)](https://github.com/codecrafters-io/build-your-own-x#uncategorized)
Lists: [Testing](https://github.com/TheJambo/awesome-testing), [Playwright](https://github.com/mxschmitt/awesome-playwright)

## 7. Git, branches, PR flow and CI
Covers: commits, branches, pull requests, checks on every push
Code: tiga/codesync.py, tiga/ship.py
Build: Your own small Git that can commit, branch and go back to an older version
Shows: You can undo a bad change on a client's site without panic
Guide: [ugit: Learn Git Internals by Building Git Yourself](https://www.leshenko.net/p/ugit/)
Section: [Git](https://github.com/codecrafters-io/build-your-own-x#build-your-own-git)
Lists: [Git tips](https://github.com/git-tips/tips), [Git cheat sheet](https://github.com/arslanbilal/git-cheat-sheet), [CI and delivery](https://github.com/cicdops/awesome-ciandcd)

## 8. Auth and security
Covers: OAuth, CSRF, prompt injection, secrets, least privilege
Code: tiga/gmail_service.py, tiga/brain.py
Build: A login for the shop owner's enquiry list, then three attacks on it that you try and stop
Shows: Customer details stay private on the sites you build
Guide: [OWASP authentication cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
Section: [Uncategorized (single sign-on, same-origin policy)](https://github.com/codecrafters-io/build-your-own-x#uncategorized)
Lists: [Web security](https://github.com/qazbnm456/awesome-web-security), [Application security](https://github.com/paragonie/awesome-appsec)

## 9. Email as a protocol
Covers: SMTP, IMAP, SPF, DKIM, DMARC, deliverability, compliance
Code: tiga/mailer.py
Build: A template engine that turns an enquiry into a tidy confirmation email, sent only to yourself
Shows: Customers get a proper reply the moment they write to a shop
Guide: [A Template Engine](https://aosabook.org/en/500L/a-template-engine.html)
Section: [Template Engine](https://github.com/codecrafters-io/build-your-own-x#build-your-own-template-engine)
Lists: [Emails](https://github.com/jonathandion/awesome-emails)

## 10. Distributed systems and system design
Covers: queues, caching, load balancing, consistency, observability, scaling this app to many users
Build: A load balancer that keeps a shop's site up while you stop one of its two servers
Shows: You can say honestly what a small shop needs, and what it doesn't need to pay for
Guide: [Let's Create a Simple Load Balancer](https://kasvith.me/posts/lets-create-a-simple-lb-go/)
Section: [Distributed Systems](https://github.com/codecrafters-io/build-your-own-x#build-your-own-distributed-systems)
Lists: [Software architecture](https://github.com/simonaronsson/awesome-software-architecture), [Microservices](https://github.com/mfornos/awesome-microservices), [Site reliability](https://github.com/dastergon/awesome-sre)

## 11. LLM and agent patterns
Covers: tool use, workflows vs agents, evaluation
Code: tiga/crew.py, tiga/interview.py
Build: A shop assistant that answers only from the shop's own pages, with twenty test questions it must pass
Shows: An AI feature a client can trust, because you can show how you tested it
Guide: [RAG from scratch](https://github.com/langchain-ai/rag-from-scratch)
Section: [AI Model](https://github.com/codecrafters-io/build-your-own-x#build-your-own-ai-model)
Lists: [Generative AI](https://github.com/steven2358/awesome-generative-ai), [Claude Code](https://github.com/hesreallyhim/awesome-claude-code)

## 12. Mobile apps, client work and interview drills
Covers: React Native, scope and quotes, handover, system-design prompts, behavioural stories from this project
Code: tiga/billing.py, tiga/deals.py
Week: 3
Build: A booking app for the same shop, running on your own phone, with a one-page scope and price as if it were sold
Shows: You build mobile apps too, and you can quote for one
Guide: [Expo tutorial](https://docs.expo.dev/tutorial/introduction/)
Section: [Uncategorized (React Native app)](https://github.com/codecrafters-io/build-your-own-x#uncategorized)
Lists: [React Native](https://github.com/jondot/awesome-react-native), [Design principles](https://github.com/robinstickel/awesome-design-principles)
