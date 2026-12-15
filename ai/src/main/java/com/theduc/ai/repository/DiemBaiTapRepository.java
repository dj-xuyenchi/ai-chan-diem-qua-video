package com.theduc.ai.repository;

import java.util.List;
import java.util.Optional;

import org.springframework.data.jpa.repository.JpaRepository;

import com.theduc.ai.entity.DiemBaiTap;

public interface DiemBaiTapRepository extends JpaRepository<DiemBaiTap, Long> {

	List<DiemBaiTap> findAllByBaiTapIdInAndHocSinhIdIn(List<Long> baiTapIds, List<Long> hocSinhIds);

	Optional<DiemBaiTap> findByBaiTapIdAndHocSinhId(Long baiTapId, Long hocSinhId);

	void deleteByBaiTapIdAndHocSinhId(Long baiTapId, Long hocSinhId);
}
