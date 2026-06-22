# ROOMAI FINAL FORENSIC AUDIT

Ты выступаешь как Principal Engineer, Staff Architect, Security Auditor, SRE Lead, FinOps Lead и Due Diligence Auditor одновременно.

Твоя задача НЕ улучшать проект.

Твоя задача — доказать, готов ли RoomAI к запуску на реальных платящих пользователях.

Отчет должен быть максимально жестким.

Относись к проекту как к стартапу, в который фонд собирается инвестировать $1,000,000.

Если найдешь проблему — докажи ее кодом.

Если считаешь что проблема исправлена — докажи это кодом.

Запрещено писать:

* "вероятно"
* "скорее всего"
* "выглядит исправленным"
* "похоже работает"

Каждое утверждение должно содержать доказательства.

---

## ГЛАВНАЯ ЦЕЛЬ

Провести полный forensic audit ВСЕЙ кодовой базы.

Не только backend.

Проверить:

1. Backend
2. Frontend
3. Mobile
4. Celery
5. Queue
6. EventBus
7. Redis
8. PostgreSQL
9. Billing
10. Refund
11. Affiliate
12. Sponsored Products
13. Product Matching
14. ML Pipeline
15. Runtime Graph
16. Docker
17. Configs
18. Environment Variables
19. Authentication
20. Authorization
21. Storage
22. CDN
23. Monitoring
24. Logging
25. Recovery
26. Deployment readiness

---

## ОБЯЗАТЕЛЬНОЕ ТРЕБОВАНИЕ

Для каждого найденного риска показать:

FILE
LINE
FUNCTION
EXECUTION PATH
IMPACT
REPRODUCTION
FIX

Пример:

FILE:
api/routes/tasks.py

LINE:
487

FUNCTION:
create_task

EXECUTION PATH:
create_task()
→ db.begin()
→ create DBTask
→ create OutboxEvent
→ commit()

PROBLEM:
...

IMPACT:
...

FIX:
...

---

ЧАСТЬ 1
BILLING AUDIT
-------------

Проверить полностью:

* списание кредитов
* возврат кредитов
* двойные списания
* двойные возвраты
* race conditions
* variants_count
* smart brush
* object replacement
* retries
* rerolls
* billing atomicity
* transactional outbox

Доказать:

может ли пользователь:

* получить генерацию бесплатно
* получить две генерации за один кредит
* потерять кредит без результата
* получить двойной refund
* увести баланс в минус

Нужны реальные execution traces.

---

ЧАСТЬ 2
QUEUE AUDIT
-----------

Проверить:

* Celery
* Redis
* Outbox Processor
* Recovery

Найти:

* ghost tasks
* duplicate tasks
* lost tasks
* retry storms
* dead letters

Проверить:

exactly once
at least once
at most once

Определить реальное поведение системы.

---

ЧАСТЬ 3
SSE / EVENT BUS AUDIT
---------------------

Подтвердить или опровергнуть:

* DB-less SSE
* отсутствие polling PostgreSQL
* отсутствие удержания DB connection

Показать:

call graph stream_task

Проверить:

* RedisEventBus
* PostgreSQLEventBus
* fallback paths
* production startup

Ответить:

может ли 1000 SSE клиентов положить систему.

---

ЧАСТЬ 4
SECURITY AUDIT
--------------

Проверить:

* SSRF
* SQL Injection
* Command Injection
* Path Traversal
* XSS
* CSRF
* JWT
* Auth bypass
* Admin bypass
* Rate limiting
* Prompt injection
* File upload abuse
* Storage abuse
* API key leakage

Каждый вывод подкрепить кодом.

---

ЧАСТЬ 5
AFFILIATE AUDIT
---------------

Проверить полный цикл:

click
→ redirect
→ subid
→ partner
→ postback
→ revenue

Ответить:

может ли RoomAI:

* потерять комиссию
* получить двойную комиссию
* потерять атрибуцию
* начислить комиссию не тому пользователю

Показать кодовые пути.

---

ЧАСТЬ 6
SPONSORED PRODUCTS AUDIT
------------------------

Проверить:

* sponsored injection
* ranking
* boost
* abuse cases

Ответить:

может ли рекламодатель купить выдачу полностью.

Показать формулу ранжирования.

---

ЧАСТЬ 7
ML PIPELINE AUDIT
-----------------

Проверить:

* RuntimeJobGraph
* Generation
* Preprocess
* Postprocess
* Object Replace
* Smart Brush
* Smart Generate

Проверить:

* retries
* rerolls
* cost amplification
* infinite loops

Ответить:

может ли один пользователь генерировать убытки.

---

ЧАСТЬ 8
UNIT ECONOMICS AUDIT
--------------------

Посчитать фактическую себестоимость.

Использовать реальные вызовы:

* FAL
* OpenRouter
* Claude
* GPT
* Storage
* Redis
* PostgreSQL

Посчитать:

COGS на:

* Full Redesign
* Smart Redesign
* Object Replace
* Smart Brush

Ответить:

при каких сценариях проект становится убыточным.

---

ЧАСТЬ 9
DATABASE AUDIT
--------------

Проверить:

* indexes
* foreign keys
* transactions
* locks
* row contention
* connection pools

Ответить:

что сломается первым на:

100 users
500 users
1000 users
10000 users

---

ЧАСТЬ 10
LOAD & SCALE AUDIT
------------------

Построить реальные bottlenecks.

Не предполагать.

Найти конкретные:

* O(N)
* N+1
* memory leaks
* unbounded collections
* blocking IO
* sync code in async paths

---

ЧАСТЬ 11
FRONTEND AUDIT
--------------

Проверить:

* React
* Mobile
* API integration
* SSE
* Upload flows
* Error handling

Ответить:

может ли фронт:

* создавать дубли задач
* ломать биллинг
* обходить affiliate
* терять результаты

---

ЧАСТЬ 12
DEPLOYMENT AUDIT
----------------

Проверить:

* Docker
* Compose
* Kubernetes readiness
* Health checks
* Secrets
* Environment Variables
* Backup strategy
* Restore strategy

---

## ФИНАЛЬНЫЙ ОТЧЕТ

Вернуть:

1. Production Readiness Score (0-100)

2. Таблицу:

P0
P1
P2
P3

с количеством проблем.

3. Список всех найденных уязвимостей.

4. Список подтвержденных исправлений.

5. Список неподтвержденных заявлений.

6. Список мест, где требуются реальные интеграционные тесты.

7. Список мест, где требуются нагрузочные тесты.

8. Вердикт:

A) READY FOR PRODUCTION

или

B) NOT READY FOR PRODUCTION

9. Если NOT READY:

выдать пошаговый remediation plan.

10. Для каждого пункта приложить доказательства:

* файлы
* строки
* кодовые пути
* причины
* последствия

Нельзя делать вывод без доказательств из кода.

Если доказательств нет — писать:

"UNVERIFIED CLAIM".

Любые заявления об исправлениях должны быть подтверждены фактическим кодом.
