-- Proposal only. H00 owns integration and migration order.
CREATE TABLE ama_h02_resource (id varchar(64) PRIMARY KEY, kind varchar(24) NOT NULL, owner varchar(128) NOT NULL, revision integer NOT NULL, data json NOT NULL);
CREATE INDEX ix_ama_h02_resource_owner ON ama_h02_resource(owner);
CREATE TABLE ama_h02_idempotency (actor varchar(128) NOT NULL, action varchar(160) NOT NULL, key varchar(128) NOT NULL, digest varchar(64) NOT NULL, response json NOT NULL, PRIMARY KEY(actor,action,key));
CREATE TABLE ama_h02_order_origin (origin_type varchar(16) NOT NULL, origin_id varchar(64) NOT NULL, order_id varchar(64) NOT NULL UNIQUE, PRIMARY KEY(origin_type,origin_id));
-- Rollback: only isolated empty/test DB, drop origin, idempotency, resource in that order. Never discard orders in live DB.
