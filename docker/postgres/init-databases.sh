set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-EOSQL
    CREATE DATABASE real_estate;
    CREATE DATABASE buildak;
EOSQL
