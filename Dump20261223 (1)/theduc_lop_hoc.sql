-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: theduc
-- ------------------------------------------------------
-- Server version	8.0.46

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `lop_hoc`
--

DROP TABLE IF EXISTS `lop_hoc`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `lop_hoc` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `giao_vien_id` bigint NOT NULL,
  `ma_lop` varchar(50) NOT NULL,
  `ngay_cap_nhat` datetime(6) NOT NULL,
  `ngay_tao` datetime(6) NOT NULL,
  `ten_lop` varchar(150) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `UK222ix2y1lcf4tdm4gql5jm34e` (`ma_lop`)
) ENGINE=InnoDB AUTO_INCREMENT=24 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `lop_hoc`
--

LOCK TABLES `lop_hoc` WRITE;
/*!40000 ALTER TABLE `lop_hoc` DISABLE KEYS */;
INSERT INTO `lop_hoc` VALUES (9,8,'DEMO-GDTC-26-01','2026-08-25 19:14:21.000000','2026-08-25 19:14:21.000000','Thể dục đại cương - Nhóm 01 (Mẫu)'),(10,8,'DEMO-GDTC-26-02','2026-08-28 15:14:22.000000','2026-08-28 15:14:22.000000','Thể dục đại cương - Nhóm 02 (Mẫu)'),(11,8,'DEMO-GDTC-26-03','2026-08-31 12:14:22.000000','2026-08-31 12:14:22.000000','Thể dục đại cương - Nhóm 03 (Mẫu)'),(12,8,'DEMO-GDTC-26-04','2026-09-03 17:14:22.000000','2026-09-03 17:14:22.000000','Thể dục đại cương - Nhóm 04 (Mẫu)'),(13,8,'DEMO-GDTC-26-05','2026-09-06 17:14:22.000000','2026-09-06 17:14:22.000000','Thể dục đại cương - Nhóm 05 (Mẫu)'),(14,8,'DEMO-GDTC-26-06','2026-09-09 13:14:22.000000','2026-09-09 13:14:22.000000','Thể dục đại cương - Nhóm 06 (Mẫu)'),(15,8,'DEMO-GDTC-26-07','2026-09-12 19:14:22.000000','2026-09-12 19:14:22.000000','Thể dục đại cương - Nhóm 07 (Mẫu)'),(16,8,'DEMO-GDTC-26-08','2026-09-15 19:14:22.000000','2026-09-15 19:14:22.000000','Thể dục đại cương - Nhóm 08 (Mẫu)'),(17,8,'DEMO-GDTC-26-09','2026-09-18 13:14:22.000000','2026-09-18 13:14:22.000000','Thể dục đại cương - Nhóm 09 (Mẫu)'),(18,8,'DEMO-GDTC-26-10','2026-09-21 13:14:22.000000','2026-09-21 13:14:22.000000','Thể dục đại cương - Nhóm 10 (Mẫu)'),(19,8,'DEMO-GDTC-26-11','2026-09-24 15:14:22.000000','2026-09-24 15:14:22.000000','Thể dục đại cương - Nhóm 11 (Mẫu)'),(20,8,'DEMO-GDTC-26-12','2026-09-27 19:14:23.000000','2026-09-27 19:14:23.000000','Thể dục đại cương - Nhóm 12 (Mẫu)'),(21,8,'DEMO-GDTC-26-13','2026-09-30 13:14:23.000000','2026-09-30 13:14:23.000000','Thể dục đại cương - Nhóm 13 (Mẫu)'),(22,8,'DEMO-GDTC-26-14','2026-10-03 16:14:23.000000','2026-10-03 16:14:23.000000','Thể dục đại cương - Nhóm 14 (Mẫu)'),(23,8,'DEMO-GDTC-26-15','2026-10-06 13:14:23.000000','2026-10-06 13:14:23.000000','Thể dục đại cương - Nhóm 15 (Mẫu)');
/*!40000 ALTER TABLE `lop_hoc` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-23 19:21:00
