CREATE TABLE IF NOT EXISTS orders (
    id          SERIAL PRIMARY KEY,
    product_name VARCHAR(100) NOT NULL,
    category    VARCHAR(50)  NOT NULL,
    country     VARCHAR(50)  NOT NULL,
    amount      DECIMAL(10,2) NOT NULL,
    status      VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    NOT NULL
);

DO $$
DECLARE
    product_names      TEXT[]    := ARRAY['Laptop Pro', 'Ultrabook Slim', 'Smartphone X', 'Smartphone Lite', 'Tablette Air', 'Casque Audio', 'Écouteurs Pro', 'Montre Connectée', 'Bracelet Fitness', 'Écran 4K'];
    product_categories TEXT[]    := ARRAY['Informatique', 'Informatique', 'Mobile', 'Mobile', 'Mobile', 'Audio', 'Audio', 'Wearable', 'Wearable', 'Informatique'];
    product_prices     NUMERIC[] := ARRAY[1299.99, 999.99, 699.99, 349.99, 499.99, 249.99, 179.99, 299.99, 129.99, 449.99];
    idx            INT;
    rand_country   FLOAT;
    rand_status    FLOAT;
    chosen_country TEXT;
    chosen_status  TEXT;
BEGIN
    FOR i IN 1..700 LOOP
        idx          := floor(random() * 10 + 1)::INT;
        rand_country := random();
        rand_status  := random();

        chosen_country := CASE
            WHEN rand_country < 0.35 THEN 'France'
            WHEN rand_country < 0.55 THEN 'Allemagne'
            WHEN rand_country < 0.70 THEN 'Espagne'
            WHEN rand_country < 0.82 THEN 'Italie'
            WHEN rand_country < 0.90 THEN 'Belgique'
            WHEN rand_country < 0.95 THEN 'Suisse'
            ELSE 'Pays-Bas'
        END;

        chosen_status := CASE
            WHEN rand_status < 0.74 THEN 'completed'
            WHEN rand_status < 0.90 THEN 'cancelled'
            ELSE 'pending'
        END;

        INSERT INTO orders (product_name, category, country, amount, status, created_at)
        VALUES (
            product_names[idx],
            product_categories[idx],
            chosen_country,
            (product_prices[idx] * (0.85 + random() * 0.30))::DECIMAL(10,2),
            chosen_status,
            NOW() - (random() * 365 || ' days')::INTERVAL
        );
    END LOOP;
END $$;
