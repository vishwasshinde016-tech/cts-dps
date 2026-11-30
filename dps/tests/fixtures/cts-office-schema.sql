-- The CTS database cov_monitoring as in the office (MySQL 8.4, dump of 24 Nov 2026): structure only, no data,
-- plus 2 synthetic rows. CI only: cts-integration/test/test-db-script.sh runs the DPS database script on it.
-- cov_applied_covenant is the office RDS's of 30 Nov 2026 (SHOW CREATE TABLE): covenant_id, onboarding_status,
-- effective_date, maturity_date (the office renamed covenant_master_id and status on 26 Nov 2026).

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_applied_covenant` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `covenant_id` varchar(36) NOT NULL,
  `frequency` varchar(16) NOT NULL,
  `cron_expression` varchar(64) DEFAULT NULL,
  `start_date` date NOT NULL,
  `end_date` date DEFAULT NULL,
  `onboarding_status` varchar(16) NOT NULL,
  `snapshot_json` varchar(4000) NOT NULL,
  `condition_expression` varchar(2000) DEFAULT NULL,
  `condition_type` varchar(16) DEFAULT NULL,
  `classification` varchar(16) DEFAULT NULL,
  `threshold_source` varchar(16) NOT NULL,
  `effective_date` datetime NOT NULL,
  `maturity_date` datetime NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_applied_per_cp` (`cp_id`,`covenant_id`),
  KEY `fk_applied_covenant_master` (`covenant_id`),
  KEY `ix_applied_cp` (`cp_id`),
  KEY `ix_applied_status` (`onboarding_status`),
  CONSTRAINT `ck_applied_condition_type` CHECK ((`condition_type` in (_utf8mb4'precedent',_utf8mb4'subsequent'))),
  CONSTRAINT `ck_applied_frequency` CHECK ((`frequency` in (_utf8mb4'daily',_utf8mb4'weekly',_utf8mb4'monthly',_utf8mb4'quarterly',_utf8mb4'yearly',_utf8mb4'custom'))),
  CONSTRAINT `ck_applied_status` CHECK ((`onboarding_status` in (_utf8mb4'active',_utf8mb4'suspended',_utf8mb4'expired'))),
  CONSTRAINT `ck_applied_threshold_source` CHECK ((`threshold_source` in (_utf8mb4'master',_utf8mb4'user',_utf8mb4'ml')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_applied_covenant_18112026` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `covenant_master_id` varchar(36) NOT NULL,
  `frequency` varchar(16) NOT NULL,
  `cron_expression` varchar(64) DEFAULT NULL,
  `start_date` date NOT NULL,
  `end_date` date DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `snapshot_json` varchar(4000) NOT NULL,
  `condition_expression` varchar(2000) DEFAULT NULL,
  `condition_type` varchar(16) DEFAULT NULL,
  `classification` varchar(16) DEFAULT NULL,
  `threshold_source` varchar(16) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_applied_covenant_audit` (
  `id` varchar(36) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `change_type` varchar(32) NOT NULL,
  `old_value` varchar(128) DEFAULT NULL,
  `new_value` varchar(128) DEFAULT NULL,
  `changed_date` datetime NOT NULL,
  `changed_by` varchar(50) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_applied_audit_applied` (`applied_covenant_id`),
  KEY `ix_applied_audit_at` (`changed_date`),
  CONSTRAINT `fk_applied_audit` FOREIGN KEY (`applied_covenant_id`) REFERENCES `cov_applied_covenant` (`id`),
  CONSTRAINT `ck_applied_audit_type` CHECK ((`change_type` in (_utf8mb4'frequency',_utf8mb4'cron',_utf8mb4'status')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_assessment` (
  `id` varchar(36) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `scheduled_at` datetime NOT NULL,
  `executed_at` datetime DEFAULT NULL,
  `data_snapshot_json` varchar(4000) NOT NULL,
  `evaluated_expression` varchar(2000) DEFAULT NULL,
  `condition_expression` varchar(2000) DEFAULT NULL,
  `computed_value` varchar(2000) DEFAULT NULL,
  `computed_value_type` varchar(64) DEFAULT NULL,
  `result` varchar(24) NOT NULL,
  `error_message` varchar(2000) DEFAULT NULL,
  `assessment_note` varchar(2000) DEFAULT NULL,
  `workflow_instance_id` varchar(128) DEFAULT NULL,
  `workflow_error` varchar(500) DEFAULT NULL,
  `triggered_by` varchar(16) NOT NULL,
  `triggered_by_user` varchar(50) DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_assessment_applied` (`applied_covenant_id`),
  KEY `ix_assessment_scheduled` (`scheduled_at`),
  KEY `ix_assessment_result` (`result`),
  CONSTRAINT `fk_assessment_applied` FOREIGN KEY (`applied_covenant_id`) REFERENCES `cov_applied_covenant` (`id`),
  CONSTRAINT `ck_assessment_result` CHECK ((`result` in (_utf8mb4'compliant',_utf8mb4'breached',_utf8mb4'na',_utf8mb4'error',_utf8mb4'pending_review'))),
  CONSTRAINT `ck_assessment_status` CHECK ((`status` in (_utf8mb4'pending',_utf8mb4'in_progress',_utf8mb4'completed',_utf8mb4'pending_manual'))),
  CONSTRAINT `ck_assessment_triggered` CHECK ((`triggered_by` in (_utf8mb4'scheduled',_utf8mb4'manual')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_assessment_threshold` (
  `id` varchar(36) NOT NULL,
  `assessment_id` varchar(36) NOT NULL,
  `ordinal` int NOT NULL,
  `measure` varchar(512) NOT NULL,
  `operator` varchar(8) NOT NULL,
  `threshold_value` varchar(512) NOT NULL,
  `actual_value` varchar(512) DEFAULT NULL,
  `value_type` varchar(16) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_assessment_threshold_ord` (`assessment_id`,`ordinal`),
  KEY `ix_assessment_threshold_assmt` (`assessment_id`),
  CONSTRAINT `fk_assessment_threshold_assmt` FOREIGN KEY (`assessment_id`) REFERENCES `cov_assessment` (`id`),
  CONSTRAINT `ck_assessment_threshold_type` CHECK ((`value_type` in (_utf8mb4'number',_utf8mb4'string',_utf8mb4'boolean',_utf8mb4'date')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_borrower_cp_data` (
  `id` varchar(36) DEFAULT NULL,
  `BORROWER_ID` varchar(100) DEFAULT NULL,
  `BORROWER_NAME` varchar(255) DEFAULT NULL,
  `CP_ID` varchar(64) DEFAULT NULL,
  `BUSINESS_SEGMENT` varchar(500) DEFAULT NULL,
  `SECTOR` varchar(500) DEFAULT NULL,
  `PURPOSE` varchar(4000) DEFAULT NULL,
  `APPROVAL_STATUS` varchar(16) DEFAULT NULL,
  `PARENT_CP_id` varchar(64) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_compliance_certificate` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `file_id` varchar(128) NOT NULL,
  `file_name` varchar(260) NOT NULL,
  `uploaded_by` varchar(50) NOT NULL,
  `uploaded_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_compliance_certificate_cp` (`cp_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_attachment` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `file_id` varchar(128) NOT NULL,
  `file_name` varchar(260) NOT NULL,
  `uploaded_by` varchar(50) NOT NULL,
  `uploaded_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_covenant_attachment_ac` (`applied_covenant_id`),
  KEY `ix_covenant_attachment_cp` (`cp_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_disposition` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `assessment_id` varchar(36) DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `extension_date` date DEFAULT NULL,
  `status_source` varchar(16) NOT NULL,
  `note` varchar(1000) DEFAULT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_covenant_disposition` (`cp_id`,`applied_covenant_id`),
  KEY `ix_covenant_disposition_cp` (`cp_id`),
  CONSTRAINT `ck_covenant_disposition_ext` CHECK (((`status` <> _utf8mb4'extension') or (`extension_date` is not null))),
  CONSTRAINT `ck_covenant_disposition_source` CHECK ((`status_source` in (_utf8mb4'system',_utf8mb4'user',_utf8mb4'ai'))),
  CONSTRAINT `ck_covenant_disposition_status` CHECK ((`status` in (_utf8mb4'complied',_utf8mb4'breached',_utf8mb4'waiver',_utf8mb4'extension')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_master` (
  `id` varchar(36) NOT NULL,
  `name` varchar(255) NOT NULL,
  `category` varchar(32) NOT NULL,
  `description` text,
  `business_segments` varchar(2000) NOT NULL,
  `condition_expression` text,
  `referenced_measures` text,
  `islamic_banking` bit(1) DEFAULT NULL,
  `industries` text,
  `countries_of_risk` text,
  `countries_of_incorporation` text,
  `credit_proposal_types` text,
  `legal_entity_types` text,
  `facility_types` text,
  `collateral_types` text,
  `assessment_type` varchar(16) DEFAULT NULL,
  `default_frequency` varchar(16) NOT NULL,
  `default_cron` varchar(64) DEFAULT NULL,
  `is_custom` bit(1) NOT NULL,
  `owner_cp_id` varchar(64) DEFAULT NULL,
  `active` bit(1) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_covenant_master_category` (`category`),
  KEY `ix_covenant_master_active` (`active`),
  KEY `ix_covenant_master_owner` (`owner_cp_id`),
  CONSTRAINT `ck_covenant_assessment_type` CHECK ((`assessment_type` in (_utf8mb4'auto',_utf8mb4'manual'))),
  CONSTRAINT `ck_covenant_master_cat` CHECK ((`category` in (_utf8mb4'financial',_utf8mb4'non_financial')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_master_18112026` (
  `id` varchar(36) NOT NULL,
  `name` varchar(255) NOT NULL,
  `category` varchar(32) NOT NULL,
  `description` text,
  `business_segments` varchar(2000) NOT NULL,
  `condition_expression` text,
  `referenced_measures` text,
  `islamic_banking` bit(1) DEFAULT NULL,
  `industries` text,
  `countries_of_risk` text,
  `countries_of_incorporation` text,
  `credit_proposal_types` text,
  `legal_entity_types` text,
  `facility_types` text,
  `collateral_types` text,
  `assessment_type` varchar(16) DEFAULT NULL,
  `default_frequency` varchar(16) NOT NULL,
  `default_cron` varchar(64) DEFAULT NULL,
  `is_custom` bit(1) NOT NULL,
  `owner_cp_id` varchar(64) DEFAULT NULL,
  `active` bit(1) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_recommendation` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `covenant_master_id` varchar(36) NOT NULL,
  `match_reason` varchar(500) DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `created_date` datetime NOT NULL,
  `modified_date` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_recommendation_cp_master` (`cp_id`,`covenant_master_id`),
  KEY `fk_recommendation_master` (`covenant_master_id`),
  KEY `ix_recommendation_cp` (`cp_id`),
  KEY `ix_recommendation_status` (`status`),
  CONSTRAINT `fk_recommendation_master` FOREIGN KEY (`covenant_master_id`) REFERENCES `cov_covenant_master` (`id`),
  CONSTRAINT `ck_recommendation_status` CHECK ((`status` in (_utf8mb4'suggested',_utf8mb4'accepted',_utf8mb4'rejected',_utf8mb4'manual_add')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_covenant_status_audit` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `assessment_id` varchar(36) DEFAULT NULL,
  `old_status` varchar(16) DEFAULT NULL,
  `new_status` varchar(16) NOT NULL,
  `old_extension_date` date DEFAULT NULL,
  `new_extension_date` date DEFAULT NULL,
  `source` varchar(16) NOT NULL,
  `rationale` varchar(512) DEFAULT NULL,
  `changed_by` varchar(50) NOT NULL,
  `changed_date` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_covenant_status_audit_cp` (`cp_id`),
  KEY `ix_covenant_status_audit_ac` (`applied_covenant_id`),
  CONSTRAINT `ck_covenant_status_audit_new` CHECK ((`new_status` in (_utf8mb4'complied',_utf8mb4'breached',_utf8mb4'waiver',_utf8mb4'extension'))),
  CONSTRAINT `ck_covenant_status_audit_source` CHECK ((`source` in (_utf8mb4'system',_utf8mb4'user',_utf8mb4'ai')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_credit_proposal_cache` (
  `cp_id` varchar(64) NOT NULL,
  `business_segment` varchar(64) DEFAULT NULL,
  `sector` varchar(64) DEFAULT NULL,
  `attributes_json` varchar(4000) NOT NULL,
  `fetched_at` datetime NOT NULL,
  `obligor_id` varchar(64) DEFAULT NULL,
  `parent_cp_id` varchar(64) DEFAULT NULL,
  `rm_user_id` varchar(64) DEFAULT NULL,
  `wrm_user_id` varchar(64) DEFAULT NULL,
  PRIMARY KEY (`cp_id`),
  KEY `ix_cp_cache_fetched_at` (`fetched_at`),
  KEY `ix_cp_cache_obligor` (`obligor_id`),
  KEY `ix_cp_cache_parent` (`parent_cp_id`),
  KEY `ix_cp_cache_rm` (`rm_user_id`),
  KEY `ix_cp_cache_wrm` (`wrm_user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_data_source` (
  `id` varchar(36) NOT NULL,
  `name` varchar(255) NOT NULL,
  `type` varchar(16) NOT NULL,
  `description` varchar(2000) DEFAULT NULL,
  `connection_config_json` varchar(2000) NOT NULL,
  `active` bit(1) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_data_source_name` (`name`),
  KEY `ix_data_source_active` (`active`),
  CONSTRAINT `ck_data_source_type` CHECK ((`type` in (_utf8mb4'rest',_utf8mb4'mssql')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_data_source_table` (
  `id` varchar(36) NOT NULL,
  `data_source_id` varchar(36) NOT NULL,
  `name` varchar(255) NOT NULL,
  `schema_name` varchar(128) DEFAULT NULL,
  `table_name` varchar(128) NOT NULL,
  `entity_key_column` varchar(128) NOT NULL,
  `as_of_column` varchar(128) NOT NULL,
  `table_layout` varchar(16) NOT NULL,
  `code_column` varchar(128) DEFAULT NULL,
  `value_column` varchar(128) DEFAULT NULL,
  `active` bit(1) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  `entity_key_level` varchar(16) NOT NULL DEFAULT 'cp_id',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_dst_source_name` (`data_source_id`,`name`),
  KEY `ix_dst_data_source` (`data_source_id`),
  CONSTRAINT `fk_dst_data_source` FOREIGN KEY (`data_source_id`) REFERENCES `cov_data_source` (`id`),
  CONSTRAINT `ck_dst_entity_key_level` CHECK ((`entity_key_level` in (_utf8mb4'cp_id',_utf8mb4'obligor_id'))),
  CONSTRAINT `ck_dst_layout` CHECK ((`table_layout` in (_utf8mb4'columnar',_utf8mb4'key_value')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_document_upload` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `covenant_id` varchar(36) DEFAULT NULL,
  `document_version_id` varchar(36) NOT NULL,
  `file_name` varchar(260) NOT NULL,
  `content_type` varchar(128) NOT NULL,
  `file_size_bytes` bigint NOT NULL,
  `sha256` varchar(64) NOT NULL,
  `object_key` varchar(512) NOT NULL,
  `storage_path` varchar(1200) NOT NULL,
  `metadata_json` varchar(4000) NOT NULL,
  `receipt_timestamp` datetime NOT NULL,
  `accepted` bit(1) NOT NULL,
  `uploaded_by` varchar(50) NOT NULL,
  `uploaded_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_document_upload_version` (`document_version_id`),
  UNIQUE KEY `uk_document_upload_object_key` (`object_key`),
  KEY `ix_document_upload_cp` (`cp_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_expression_change_log` (
  `id` varchar(36) NOT NULL,
  `covenant_id` varchar(36) NOT NULL,
  `old_expression` varchar(2000) DEFAULT NULL,
  `new_expression` varchar(2000) NOT NULL,
  `changed_date` datetime NOT NULL,
  `changed_by` varchar(50) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_change_log_covenant` (`covenant_id`),
  KEY `ix_change_log_at` (`changed_date`),
  CONSTRAINT `fk_change_log_covenant` FOREIGN KEY (`covenant_id`) REFERENCES `cov_covenant_master` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_ingestion_state` (
  `id` varchar(36) NOT NULL,
  `data_source_table_id` varchar(36) NOT NULL,
  `entity_key` varchar(128) NOT NULL,
  `staged_as_of` date DEFAULT NULL,
  `staged_ingested_at` datetime DEFAULT NULL,
  `source_changed_at` datetime DEFAULT NULL,
  `next_eligible_at` datetime DEFAULT NULL,
  `last_status` varchar(16) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_ingestion_state_dst_entity` (`data_source_table_id`,`entity_key`),
  CONSTRAINT `fk_ingestion_state_dst` FOREIGN KEY (`data_source_table_id`) REFERENCES `cov_data_source_table` (`id`),
  CONSTRAINT `ck_ingestion_state_status` CHECK ((`last_status` in (_utf8mb4'ok',_utf8mb4'skipped',_utf8mb4'failed')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_measure` (
  `id` varchar(36) NOT NULL,
  `code` varchar(64) NOT NULL,
  `name` varchar(255) NOT NULL,
  `description` varchar(2000) DEFAULT NULL,
  `data_source_table_id` varchar(36) NOT NULL,
  `source_column` varchar(128) DEFAULT NULL,
  `source_code` varchar(128) DEFAULT NULL,
  `default_aggregation` varchar(16) NOT NULL,
  `data_type` varchar(16) NOT NULL,
  `unit` varchar(32) DEFAULT NULL,
  `active` bit(1) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_measure_code` (`code`),
  KEY `ix_measure_active` (`active`),
  KEY `ix_measure_table` (`data_source_table_id`),
  CONSTRAINT `fk_measure_dst` FOREIGN KEY (`data_source_table_id`) REFERENCES `cov_data_source_table` (`id`),
  CONSTRAINT `ck_measure_agg` CHECK ((`default_aggregation` in (_utf8mb4'avg',_utf8mb4'sum',_utf8mb4'min',_utf8mb4'max',_utf8mb4'latest',_utf8mb4'current',_utf8mb4'count'))),
  CONSTRAINT `ck_measure_dtype` CHECK ((`data_type` in (_utf8mb4'number',_utf8mb4'string',_utf8mb4'date',_utf8mb4'boolean')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_monitoring_schedule` (
  `id` varchar(36) NOT NULL,
  `applied_covenant_id` varchar(36) NOT NULL,
  `quartz_job_key` varchar(128) NOT NULL,
  `cron_expression` varchar(64) NOT NULL,
  `next_run_at` datetime DEFAULT NULL,
  `last_run_at` datetime DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_schedule_applied` (`applied_covenant_id`),
  KEY `ix_schedule_next` (`next_run_at`),
  CONSTRAINT `fk_schedule_applied` FOREIGN KEY (`applied_covenant_id`) REFERENCES `cov_applied_covenant` (`id`),
  CONSTRAINT `ck_schedule_status` CHECK ((`status` in (_utf8mb4'scheduled',_utf8mb4'paused')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_notification_audit` (
  `id` varchar(36) NOT NULL,
  `run_id` varchar(64) NOT NULL,
  `email_to` varchar(256) DEFAULT NULL,
  `email_cc` varchar(256) DEFAULT NULL,
  `cp_ids` varchar(2000) DEFAULT NULL,
  `request_body` varchar(4000) DEFAULT NULL,
  `response_body` varchar(4000) DEFAULT NULL,
  `http_status` int DEFAULT NULL,
  `outcome` varchar(16) NOT NULL,
  `error_message` varchar(512) DEFAULT NULL,
  `duration_ms` bigint DEFAULT NULL,
  `changed_by` varchar(50) NOT NULL,
  `changed_date` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_notification_audit_run` (`run_id`),
  KEY `ix_notification_audit_changed` (`changed_date`),
  CONSTRAINT `ck_notification_audit_outcome` CHECK ((`outcome` in (_utf8mb4'success',_utf8mb4'failed')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_obligor_cp_map` (
  `id` varchar(36) NOT NULL,
  `obligor_id` varchar(64) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_obligor_cp_map_cp` (`cp_id`),
  KEY `ix_obligor_cp_map_obligor` (`obligor_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_ops_audit` (
  `id` varchar(36) NOT NULL,
  `action` varchar(64) NOT NULL,
  `target_type` varchar(32) NOT NULL,
  `target_id` varchar(128) DEFAULT NULL,
  `performed_by` varchar(50) NOT NULL,
  `params_summary` varchar(2000) DEFAULT NULL,
  `outcome` varchar(16) NOT NULL,
  `detail` varchar(2000) DEFAULT NULL,
  `performed_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ops_audit_performed_at` (`performed_at`),
  CONSTRAINT `ck_ops_audit_outcome` CHECK ((`outcome` in (_utf8mb4'success',_utf8mb4'failure')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_reporting_setting` (
  `id` varchar(36) NOT NULL,
  `fiscal_year_start_month` int NOT NULL,
  `periodic_includes_current_period` bit(1) NOT NULL,
  `due_soon_days` int NOT NULL,
  `upcoming_window_days` int NOT NULL,
  `starting_soon_days` int NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  CONSTRAINT `ck_reporting_due_soon_days` CHECK ((`due_soon_days` between 1 and 365)),
  CONSTRAINT `ck_reporting_fiscal_month` CHECK ((`fiscal_year_start_month` between 1 and 12)),
  CONSTRAINT `ck_reporting_starting_soon_days` CHECK ((`starting_soon_days` between 1 and 365)),
  CONSTRAINT `ck_reporting_upcoming_days` CHECK ((`upcoming_window_days` between 1 and 365))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_staging_value` (
  `id` varchar(36) NOT NULL,
  `data_source_table_id` varchar(36) NOT NULL,
  `entity_key` varchar(128) NOT NULL,
  `as_of_date` date NOT NULL,
  `item_code` varchar(128) NOT NULL,
  `num_value` decimal(38,6) DEFAULT NULL,
  `str_value` varchar(2000) DEFAULT NULL,
  `date_value` date DEFAULT NULL,
  `bool_value` bit(1) DEFAULT NULL,
  `data_type` varchar(16) NOT NULL,
  `ingested_at` datetime NOT NULL,
  `ingest_batch_id` varchar(36) NOT NULL,
  `created_date` datetime NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `modified_date` datetime NOT NULL,
  `modified_by` varchar(50) NOT NULL,
  `version` varchar(36) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_staging_value` (`data_source_table_id`,`entity_key`,`as_of_date`,`item_code`),
  KEY `ix_staging_value_entity_asof` (`entity_key`,`as_of_date`),
  CONSTRAINT `fk_staging_value_dst` FOREIGN KEY (`data_source_table_id`) REFERENCES `cov_data_source_table` (`id`),
  CONSTRAINT `ck_staging_value_dtype` CHECK ((`data_type` in (_utf8mb4'number',_utf8mb4'string',_utf8mb4'date',_utf8mb4'boolean')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cov_threshold_audit` (
  `id` varchar(36) NOT NULL,
  `cp_id` varchar(64) NOT NULL,
  `covenant_master_id` varchar(36) NOT NULL,
  `applied_covenant_id` varchar(36) DEFAULT NULL,
  `source` varchar(16) NOT NULL,
  `event` varchar(16) NOT NULL,
  `old_expression` varchar(2000) DEFAULT NULL,
  `new_expression` varchar(2000) DEFAULT NULL,
  `confidence` decimal(5,4) DEFAULT NULL,
  `rationale` varchar(512) DEFAULT NULL,
  `changed_by` varchar(50) NOT NULL,
  `changed_date` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_threshold_audit_cp` (`cp_id`,`changed_date`),
  KEY `ix_threshold_audit_applied` (`applied_covenant_id`),
  CONSTRAINT `ck_threshold_audit_event` CHECK ((`event` in (_utf8mb4'recommended',_utf8mb4'applied'))),
  CONSTRAINT `ck_threshold_audit_source` CHECK ((`source` in (_utf8mb4'master',_utf8mb4'user',_utf8mb4'ml')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `flyway_schema_history` (
  `installed_rank` int NOT NULL,
  `version` varchar(50) DEFAULT NULL,
  `description` varchar(200) NOT NULL,
  `type` varchar(20) NOT NULL,
  `script` varchar(1000) NOT NULL,
  `checksum` int DEFAULT NULL,
  `installed_by` varchar(100) NOT NULL,
  `installed_on` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `execution_time` int NOT NULL,
  `success` tinyint(1) NOT NULL,
  PRIMARY KEY (`installed_rank`),
  KEY `flyway_schema_history_s_idx` (`success`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_blob_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `BLOB_DATA` varbinary(4000) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  CONSTRAINT `FK_QRTZ_BLOB_TRIGGERS` FOREIGN KEY (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`) REFERENCES `qrtz_triggers` (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_calendars` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `CALENDAR_NAME` varchar(200) NOT NULL,
  `CALENDAR` varbinary(4000) NOT NULL,
  PRIMARY KEY (`SCHED_NAME`,`CALENDAR_NAME`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_cron_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `CRON_EXPRESSION` varchar(120) NOT NULL,
  `TIME_ZONE_ID` varchar(80) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  CONSTRAINT `FK_QRTZ_CRON_TRIGGERS` FOREIGN KEY (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`) REFERENCES `qrtz_triggers` (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_fired_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `ENTRY_ID` varchar(95) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `INSTANCE_NAME` varchar(200) NOT NULL,
  `FIRED_TIME` bigint NOT NULL,
  `SCHED_TIME` bigint NOT NULL,
  `PRIORITY` int NOT NULL,
  `STATE` varchar(16) NOT NULL,
  `JOB_NAME` varchar(200) DEFAULT NULL,
  `JOB_GROUP` varchar(200) DEFAULT NULL,
  `IS_NONCONCURRENT` bit(1) DEFAULT NULL,
  `REQUESTS_RECOVERY` bit(1) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`ENTRY_ID`),
  KEY `IDX_QRTZ_FT_TRIG_INST_NAME` (`SCHED_NAME`,`INSTANCE_NAME`),
  KEY `IDX_QRTZ_FT_INST_JOB_RR` (`SCHED_NAME`,`INSTANCE_NAME`,`REQUESTS_RECOVERY`),
  KEY `IDX_QRTZ_FT_J_G` (`SCHED_NAME`,`JOB_NAME`,`JOB_GROUP`),
  KEY `IDX_QRTZ_FT_JG` (`SCHED_NAME`,`JOB_GROUP`),
  KEY `IDX_QRTZ_FT_T_G` (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  KEY `IDX_QRTZ_FT_TG` (`SCHED_NAME`,`TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_job_details` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `JOB_NAME` varchar(200) NOT NULL,
  `JOB_GROUP` varchar(200) NOT NULL,
  `DESCRIPTION` varchar(250) DEFAULT NULL,
  `JOB_CLASS_NAME` varchar(250) NOT NULL,
  `IS_DURABLE` bit(1) NOT NULL,
  `IS_NONCONCURRENT` bit(1) NOT NULL,
  `IS_UPDATE_DATA` bit(1) NOT NULL,
  `REQUESTS_RECOVERY` bit(1) NOT NULL,
  `JOB_DATA` varbinary(4000) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`JOB_NAME`,`JOB_GROUP`),
  KEY `IDX_QRTZ_J_REQ_RECOVERY` (`SCHED_NAME`,`REQUESTS_RECOVERY`),
  KEY `IDX_QRTZ_J_GRP` (`SCHED_NAME`,`JOB_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_locks` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `LOCK_NAME` varchar(40) NOT NULL,
  PRIMARY KEY (`SCHED_NAME`,`LOCK_NAME`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_paused_trigger_grps` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_scheduler_state` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `INSTANCE_NAME` varchar(200) NOT NULL,
  `LAST_CHECKIN_TIME` bigint NOT NULL,
  `CHECKIN_INTERVAL` bigint NOT NULL,
  PRIMARY KEY (`SCHED_NAME`,`INSTANCE_NAME`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_simple_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `REPEAT_COUNT` bigint NOT NULL,
  `REPEAT_INTERVAL` bigint NOT NULL,
  `TIMES_TRIGGERED` bigint NOT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  CONSTRAINT `FK_QRTZ_SIMPLE_TRIGGERS` FOREIGN KEY (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`) REFERENCES `qrtz_triggers` (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_simprop_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `STR_PROP_1` varchar(512) DEFAULT NULL,
  `STR_PROP_2` varchar(512) DEFAULT NULL,
  `STR_PROP_3` varchar(512) DEFAULT NULL,
  `INT_PROP_1` int DEFAULT NULL,
  `INT_PROP_2` int DEFAULT NULL,
  `LONG_PROP_1` bigint DEFAULT NULL,
  `LONG_PROP_2` bigint DEFAULT NULL,
  `DEC_PROP_1` decimal(13,4) DEFAULT NULL,
  `DEC_PROP_2` decimal(13,4) DEFAULT NULL,
  `BOOL_PROP_1` bit(1) DEFAULT NULL,
  `BOOL_PROP_2` bit(1) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  CONSTRAINT `FK_QRTZ_SIMPROP_TRIGGERS` FOREIGN KEY (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`) REFERENCES `qrtz_triggers` (`SCHED_NAME`, `TRIGGER_NAME`, `TRIGGER_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qrtz_triggers` (
  `SCHED_NAME` varchar(120) NOT NULL,
  `TRIGGER_NAME` varchar(200) NOT NULL,
  `TRIGGER_GROUP` varchar(200) NOT NULL,
  `JOB_NAME` varchar(200) NOT NULL,
  `JOB_GROUP` varchar(200) NOT NULL,
  `DESCRIPTION` varchar(250) DEFAULT NULL,
  `NEXT_FIRE_TIME` bigint DEFAULT NULL,
  `PREV_FIRE_TIME` bigint DEFAULT NULL,
  `PRIORITY` int DEFAULT NULL,
  `TRIGGER_STATE` varchar(16) NOT NULL,
  `TRIGGER_TYPE` varchar(8) NOT NULL,
  `START_TIME` bigint NOT NULL,
  `END_TIME` bigint DEFAULT NULL,
  `CALENDAR_NAME` varchar(200) DEFAULT NULL,
  `MISFIRE_INSTR` smallint DEFAULT NULL,
  `JOB_DATA` varbinary(4000) DEFAULT NULL,
  PRIMARY KEY (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`),
  KEY `IDX_QRTZ_T_J` (`SCHED_NAME`,`JOB_NAME`,`JOB_GROUP`),
  KEY `IDX_QRTZ_T_JG` (`SCHED_NAME`,`JOB_GROUP`),
  KEY `IDX_QRTZ_T_C` (`SCHED_NAME`,`CALENDAR_NAME`),
  KEY `IDX_QRTZ_T_G` (`SCHED_NAME`,`TRIGGER_GROUP`),
  KEY `IDX_QRTZ_T_STATE` (`SCHED_NAME`,`TRIGGER_STATE`),
  KEY `IDX_QRTZ_T_N_STATE` (`SCHED_NAME`,`TRIGGER_NAME`,`TRIGGER_GROUP`,`TRIGGER_STATE`),
  KEY `IDX_QRTZ_T_N_G_STATE` (`SCHED_NAME`,`TRIGGER_GROUP`,`TRIGGER_STATE`),
  KEY `IDX_QRTZ_T_NEXT_FIRE_TIME` (`SCHED_NAME`,`NEXT_FIRE_TIME`),
  KEY `IDX_QRTZ_T_NFT_ST` (`SCHED_NAME`,`TRIGGER_STATE`,`NEXT_FIRE_TIME`),
  KEY `IDX_QRTZ_T_NFT_MISFIRE` (`SCHED_NAME`,`MISFIRE_INSTR`,`NEXT_FIRE_TIME`),
  KEY `IDX_QRTZ_T_NFT_ST_MISFIRE` (`SCHED_NAME`,`MISFIRE_INSTR`,`NEXT_FIRE_TIME`,`TRIGGER_STATE`),
  KEY `IDX_QRTZ_T_NFT_ST_MIS_GRP` (`SCHED_NAME`,`MISFIRE_INSTR`,`NEXT_FIRE_TIME`,`TRIGGER_GROUP`,`TRIGGER_STATE`),
  CONSTRAINT `FK_QRTZ_TRIGGERS_JOB` FOREIGN KEY (`SCHED_NAME`, `JOB_NAME`, `JOB_GROUP`) REFERENCES `qrtz_job_details` (`SCHED_NAME`, `JOB_NAME`, `JOB_GROUP`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;


-- 2 synthetic rows (not office data): one library covenant and one CP using it, so the C1 copy and its triggers run.
INSERT INTO cov_covenant_master (id, name, category, business_segments, default_frequency, is_custom, active,
    created_date, created_by, modified_date, modified_by, version)
VALUES ('ci-master-dscr', 'Minimum DSCR', 'financial', '[]', 'quarterly', 0, 1, UTC_TIMESTAMP(), 'ci', UTC_TIMESTAMP(), 'ci', '0');
INSERT INTO cov_applied_covenant (id, cp_id, covenant_id, frequency, start_date, onboarding_status, snapshot_json,
    condition_expression, threshold_source, effective_date, maturity_date, created_date, created_by, modified_date,
    modified_by, version)
VALUES ('ci-applied-1', 'CP-CI', 'ci-master-dscr', 'quarterly', '2026-04-01', 'active', '{}', 'DSCR >= 1.2', 'master',
    '2026-04-01', '2027-03-31', UTC_TIMESTAMP(), 'ci', UTC_TIMESTAMP(), 'ci', '0');
