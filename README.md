# Integrated Store — Website, Admin Dashboard & Mobile App
**Integrated Store — Website, Admin Dashboard & Mobile App** · Category: Integrated (Full Stack)

> Project overview document — source code is not included.

## Project Overview
A model integrated store linked with a mobile app, providing user benefits, notifications, shipping, and rewards, with unified linking between products, orders, and customers.

## Highlights
- Home, categories, product details, cart, and checkout
- User account, notifications, offers, order tracking, favorites, and reviews
- Admin dashboard for managing content and products

## Role
Full Stack developer: frontend, backend services, databases, and deployment.

## Technologies used
Next.js, Flutter, Django REST, PostgreSQL, FCM, Stripe, Docker

Details in [TECHSTACK.md](./TECHSTACK.md).

## Running web service (`web/`)

The original repository is an overview document with no source code. The `web/` folder adds a working store service for the same flow. It is a separate implementation (Python, FastAPI, SQLAlchemy, plain HTML) and is not the Next.js, Flutter or Django REST stack listed above.

What it does:
- Catalog with search, category and price filters, and stock counts.
- Cart per customer, checkout with a shipping fee (`SHIPPING_FEE`, free above `FREE_SHIPPING_OVER`), stock reduced at checkout.
- Favorites, in-app notifications on order changes, and reward points (1 point per currency unit of goods on delivery, 10 points = 1 unit off a later order).
- Order tracking by code: placed, packed, shipped, delivered, advanced one step at a time by staff.
- Reviews with star ratings, only after delivery, one per product per order.
- Staff token (`ADMIN_TOKEN`) to add products and change order status. The catalog starts empty: no product data is bundled.
- Customers are identified by an `X-Customer` header that the page generates. There are no accounts or passwords.

What it does not include: a mobile app, push notifications (FCM), Stripe or any online payment, user sign-in, product images, and any product data.

Run locally with Docker:

```
cd web
docker build -t integrated-store .
docker run -p 8000:8000 -e ADMIN_TOKEN=change-me integrated-store
```

Set `DATABASE_URL` to use PostgreSQL; without it the service uses a local SQLite file. Tests: `cd web && python -m pytest tests`.
