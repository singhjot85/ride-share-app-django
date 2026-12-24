# Use the official PostGIS image instead of installing PostGIS via apt on postgres:14.
FROM postgis/postgis:14-3.4

COPY ./create_multiple_database.sh /docker-entrypoint-initdb.d/

RUN sed -i 's/\r$//' /docker-entrypoint-initdb.d/create_multiple_database.sh \
    && chmod +x /docker-entrypoint-initdb.d/create_multiple_database.sh
