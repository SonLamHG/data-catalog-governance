# Olist e-commerce dataset

Drop the 9 Olist CSV files into this folder before running:

```bash
python -m scripts.seed_warehouse
```

## Files expected

```
olist_customers_dataset.csv
olist_geolocation_dataset.csv
olist_order_items_dataset.csv
olist_order_payments_dataset.csv
olist_order_reviews_dataset.csv
olist_orders_dataset.csv
olist_products_dataset.csv
olist_sellers_dataset.csv
product_category_name_translation.csv
```

## Where to download

Source: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

Manual: download the ZIP, extract here.

## License

Olist data is licensed CC BY-NC-SA 4.0. Academic use only.
Credit: "Olist (2018). Brazilian E-Commerce Public Dataset by Olist."

## Fallback (no download)

If these files are absent the seed script generates **synthetic data with the
same schema** — fully working but not the real Olist distribution. Still
exercises every readiness measure correctly.
