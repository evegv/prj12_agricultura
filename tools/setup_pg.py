import psycopg

with psycopg.connect(
    host="127.0.0.1", port=5432, user="postgres", password="postgres", dbname="postgres"
) as conn:
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("select 1 from pg_roles where rolname = 'symos'")
        if not cur.fetchone():
            cur.execute("create role symos login password 'symos' createdb")
            print("rol symos creado")
        else:
            print("rol symos ya existe")
        cur.execute("select 1 from pg_database where datname = 'symos'")
        if not cur.fetchone():
            cur.execute("create database symos owner symos encoding 'UTF8'")
            print("base symos creada")
        else:
            print("base symos ya existe")

with psycopg.connect(
    host="127.0.0.1", port=5432, user="symos", password="symos", dbname="symos"
) as conn:
    with conn.cursor() as cur:
        cur.execute("select current_user, current_database(), version()")
        print(cur.fetchone())
        cur.execute("show server_encoding")
        print("encoding:", cur.fetchone()[0])
