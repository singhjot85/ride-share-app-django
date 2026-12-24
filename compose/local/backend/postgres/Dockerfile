FROM postgres:14

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
    postgresql-14-postgis-3 \
    postgresql-14-postgis-3-scripts \
    && rm -rf /var/lib/apt/lists/*

COPY ./create_multiple_database.sh /docker-entrypoint-initdb.d/

RUN sed -i 's/\r$//' /docker-entrypoint-initdb.d/create_multiple_database.sh \
    && chmod +x /docker-entrypoint-initdb.d/create_multiple_database.sh
