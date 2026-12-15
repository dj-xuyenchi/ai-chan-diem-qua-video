package com.theduc.ai.entity;

import java.time.LocalDateTime;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;

import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Entity
@Table(name = "diem_bai_tap", uniqueConstraints = {
		@UniqueConstraint(name = "uk_diem_bai_tap_hoc_sinh", columnNames = {"bai_tap_id", "hoc_sinh_id"})
})
@Getter
@Setter
@NoArgsConstructor
public class DiemBaiTap {

	@Id
	@GeneratedValue(strategy = GenerationType.IDENTITY)
	private Long id;

	@Column(name = "bai_tap_id", nullable = false)
	private Long baiTapId;

	@Column(name = "hoc_sinh_id", nullable = false)
	private Long hocSinhId;

	@Column(nullable = false)
	private double diem;

	@Column(name = "nhan_xet", columnDefinition = "text")
	private String nhanXet;

	@Column(name = "giao_vien_cham_id", nullable = false)
	private Long giaoVienChamId;

	@Column(name = "ngay_cham", nullable = false)
	private LocalDateTime ngayCham;
}
