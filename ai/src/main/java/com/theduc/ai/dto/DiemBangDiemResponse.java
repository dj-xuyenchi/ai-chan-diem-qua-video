package com.theduc.ai.dto;

import java.time.LocalDateTime;

public record DiemBangDiemResponse(
		Long baiTapId,
		Long hocSinhId,
		Double diem,
		String nhanXet,
		LocalDateTime ngayCham) {
}
