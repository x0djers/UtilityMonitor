DROP ROLE IF EXISTS utility_app;
DROP ROLE IF EXISTS utility_analyst;
DROP ROLE IF EXISTS utility_operator;
DROP ROLE IF EXISTS utility_admin;

CREATE ROLE utility_admin LOGIN PASSWORD :'admin_password';
CREATE ROLE utility_operator LOGIN PASSWORD :'operator_password';
CREATE ROLE utility_analyst LOGIN PASSWORD :'analyst_password';
CREATE ROLE utility_app LOGIN PASSWORD :'app_password';

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT CONNECT ON DATABASE :"db_name" TO
    utility_admin, utility_operator, utility_analyst, utility_app;
GRANT USAGE ON SCHEMA public TO
    utility_admin, utility_operator, utility_analyst, utility_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public
    TO utility_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO utility_admin;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public
    TO utility_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO utility_app;

GRANT SELECT ON rooms, resource_types, device_models, tariff_plans,
    devices, work_types, service_works, measurements,
    incident_types, incidents TO utility_operator;
GRANT INSERT, UPDATE ON devices, measurements, service_works, incidents
    TO utility_operator;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO utility_operator;

GRANT SELECT ON rooms, resource_types, device_models, tariff_plans,
    devices, work_types, service_works, measurements,
    incident_types, incidents TO utility_analyst;
GRANT SELECT ON mv_daily_resource_consumption
    TO utility_admin, utility_operator, utility_analyst, utility_app;
