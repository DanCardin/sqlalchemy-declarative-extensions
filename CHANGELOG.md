# Changelog

## 0.20

### 0.20.0

- feat: Implement dialect agnostic audit functionality.
- feat: Support MySQL `Schemas`/`Databases` as the same construct (given they're synonymous in MySQL).
- feat: Support SQLite `Triggers` and audit tables.

## 0.19

### 0.19.0

- feat: Accept a `Function` as a trigger's `execute`, creating it alongside the trigger.
- feat: Support audit tables for MySQL. The audit triggers and functions are now resolved per dialect when compared, rather than being PostgreSQL-specific at declaration time.

## 0.18


### 0.18.0

- chore: Drop official support for python 3.8/3.9. In this release code is not
  changed which breaks support, but it's no longer being tested and so will likely
  break once we start adopting newer syntax features.
- feat: Accept plain strings for every enum-valued option.
- feat: Add `Views(include=[...])`, mirroring `Functions`/`Triggers`.
- feat: Add `Procedures(include=[...])`, mirroring `Functions`/`Triggers`/`Views`.
- fix: (Snowflake) Skip views whose definition is NULL (inaccessible to the current role).

## 0.17

### 0.17.0

- feat: Add support for declaring triggers in __table_args__.
- feat: Add PARALLEL, STRICT and LEAKPROOF support to pg functions.
- fix: Rename FunctionVolatility and FunctionParallel members to lowercase.

## 0.16

### 0.16.11

- fix: Correlate the extension-schema check in pg triggers_query.

### 0.16.10

- fix: TypeError breaking constraints on declared views.

### 0.16.9

- fix: Support for duplicate PostgreSQL trigger names.
- fix: Parsing quoted ACL usernames at end of input.

### 0.16.8

- fix: Adds schema support to audit functions (that is, they will now be created in the schema of the table to avoid conflicts).

### 0.16.7

- feat: Add missing support for `exclude` on triggers.
- feat: Add support for `include` on triggers and functions.

### 0.16.6

- fix: postgresql parsing of existing function defaults.

### 0.16.5

- feat: Add support for Postgres sqlbody functions.

### 0.16.4

- fix: Handle unnamed parameters during normalization and CREATE statements.

### 0.16.3

- fix: Ensure existing functions are normalized in all cases.

### 0.16.2

- fix: Cast pg_proc char columns to Text explicitly

### 0.16.1

- fix: Use bind params regex from sqlalchemy while escaping colons.
- fix: Quote the Postgres identifiers mentioned in DROP TRIGGER.
- feat: Add REFERENCING OLD/NEW TABLE support to pg triggers.

### 0.16.0
- feat: Add parameters and volatility to Function.
- fix: Filter snowflake schema query to current_database().

## 0.15

### 0.15.13
- fix: sqlalchemy<2 import-time regression.

### 0.15.12
- fix: Enable registering zero objects (enable without declaring anything).
- fix: Add explicit relkind casts to ensure compatibility with postgres 11.
- fix: Improve quoting of role names, particularly in postgres.

### 0.15.11
- fix: Exclude extension-created objects from comparisons.
- fix: Quote audit column names.

### 0.15.10

- feat: Support alembic check.
- fix: Quote trigger name/tablenames.

### 0.15.9

- fix: Quote trigger name/tablenames.

### 0.15.8

- fix: Snowflake - Stop asserting views start with SELECT (CTEs).

### 0.15.7

- fix: Snowflake - Strip whitespace from SQL def before asserting starts with SELECT

### 0.15.6

- fix: Metadata naming_convention registration in combination with register_sqlalchemy_events.

### 0.15.5

- fix: Dont set `None` audit "context values".

### 0.15.4

- fix: Undo accidental inclusion of alembic as required dependencies.

### 0.15.3

- fix: Handle row/view metadata sequence.

### 0.15.2

- fix: Handle trigger metadata sequence.
- fix: Handle procedure metadata sequence.
- fix: Handle function metadata sequence.
- fix: Handle grant metadata sequence.
- fix: Handle role metadata sequence.
- fix: Handle schema metadata sequence.

### 0.15.1

- fix: Accept more generic sequence to roles.

### 0.15.0

- fix: Add role name coercion to postgres default grant `to` argument.
- feat: Add ability to supply environment deferred password value to postgres role.

## 0.14

### 0.14.0

- feat: Add basic support for triggers with arguments to Postgres.

## 0.13

### 0.13.0

- feat: Add support for MetaData.drop_all.
- feat: Add basic support for functions and procedures to MySQL.

## 0.12

### 0.12.0

- feat: Add basic support for triggers to MySQL.

## 0.11

### 0.11.4

- fix: Incorrect when condition paren stripping.

### 0.11.3

- fix: Use different mechanism to get WHEN clause in trigger definitions to avoid
  postgres internal error.

### 0.11.2

- fix: Add trailing semicolon to avoid syntax issue with snowflake schema ....create

### 0.11.1

- fix: Snowflake create schema emitting invalid syntax due to double string wrapping.

### 0.11.0

- feat: Add "use role" with schema.
- feat: Add snowflake-specific schema support.
- feat: Add support for declarative database.
- feat: Add support for snowflake roles.
- feat: Add support for snowflake views.
- fix: Snowflake schema name comparison casing.

## 0.10

### 0.10.0

- feat: Add separate Procedure object for postgres.

## 0.9

### 0.9.3

- feat: Allow glob matching view creation in sqlalchemy event hook.

### 0.9.2

- fix: Ignore snowflake schema casing.

### 0.9.1

- feat: Allow **view** to be a callable.
- feat: Add concept of "external" role that is ignored during comparisons.

### 0.9.0

- feat: Allow postgres specific materialized view options.
- fix: Deprecates `constraints` and `materialized` arguments
  during direct construction of generic `View` instances. Moved
  to dialect-specific variants.
- feat: add "security" option to postgres `Function`.
- feat: Add `external` option to `Role`, which can be used to reference
  non-managed roles.
- feat: Allow `Role` to be referenced by object rather than just name.
