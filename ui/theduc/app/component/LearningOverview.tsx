"use client";

import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { extendAssignmentDeadline } from "../api/classApi";
import type { LearningClassData } from "../hooks/useLearningData";
import type { UserKind } from "../domain/User";
import { Icon } from "./Icon";

type LearningOverviewProps = {
  role: UserKind;
  classes: LearningClassData[];
  loading: boolean;
  error: string;
  onOpenClass: (classId: number, assignmentId?: number) => void;
  onRefresh: () => Promise<void>;
};

type DeadlineCalendarEvent = {
  classroom: LearningClassData["classroom"];
  assignment: LearningClassData["assignments"][number];
  deadline: Date;
  studentSubmitted: boolean;
};

const WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];

function dateKey(value: Date) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
}

function calendarDates(month: Date) {
  const firstDayOffset = (new Date(month.getFullYear(), month.getMonth(), 1).getDay() + 6) % 7;
  const daysInMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cellCount = Math.ceil((firstDayOffset + daysInMonth) / 7) * 7;
  return Array.from(
    { length: cellCount },
    (_, index) => new Date(month.getFullYear(), month.getMonth(), 1 - firstDayOffset + index),
  );
}

function toDateTimeLocal(value: Date) {
  const localDate = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 16);
}

function deadlineExtensionMin(deadline: Date) {
  const minimum = new Date(deadline);
  minimum.setSeconds(0, 0);
  minimum.setMinutes(minimum.getMinutes() + 1);
  return toDateTimeLocal(minimum);
}

function deadlineExtensionValidationMessage(value: string, currentDeadline: Date) {
  if (!value) return "";
  if (currentDeadline.getTime() <= Date.now()) {
    return "Bài tập đã đến hạn, không thể gia hạn.";
  }
  const newDeadline = new Date(value).getTime();
  return Number.isFinite(newDeadline) && newDeadline > currentDeadline.getTime() && newDeadline > Date.now()
    ? ""
    : "Hạn mới phải sau hạn hiện tại và ở trong tương lai.";
}

function activityDate(classData: LearningClassData) {
  return classData.assignments
    .flatMap((assignment) => [
      assignment.ngayTao,
      ...assignment.baiNop.map((submission) => submission.ngayNop),
    ])
    .map((date) => new Date(date).getTime())
    .filter(Number.isFinite)
    .reduce((latest, date) => Math.max(latest, date), new Date(classData.classroom.ngayTao).getTime());
}

function formatDeadline(value: string) {
  return new Date(value).toLocaleString("vi-VN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function LearningOverview({
  role,
  classes,
  loading,
  error,
  onOpenClass,
  onRefresh,
}: LearningOverviewProps) {
  const [month, setMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [selectedDate, setSelectedDate] = useState(() => dateKey(new Date()));
  const [extendingEvent, setExtendingEvent] = useState<DeadlineCalendarEvent | null>(null);
  const [newDeadline, setNewDeadline] = useState("");
  const [extensionError, setExtensionError] = useState("");
  const [extensionSaving, setExtensionSaving] = useState(false);
  const [calendarMessage, setCalendarMessage] = useState("");
  const [now, setNow] = useState(0);
  const isTeacher = role === "GIAO_VIEN";
  useEffect(() => {
    const timer = window.setTimeout(() => setNow(Date.now()), 0);
    const interval = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => {
      window.clearTimeout(timer);
      window.clearInterval(interval);
    };
  }, []);
  const recentClasses = [...classes].sort((left, right) => activityDate(right) - activityDate(left)).slice(0, 4);
  const deadlineEvents = useMemo<DeadlineCalendarEvent[]>(() =>
    classes.flatMap(({ classroom, assignments }) =>
      assignments.flatMap((assignment) => {
        if (!assignment.hanNop) return [];
        const deadline = new Date(assignment.hanNop);
        if (!Number.isFinite(deadline.getTime())) return [];
        return [{
          classroom,
          assignment,
          deadline,
          studentSubmitted: assignment.baiNop.some((item) => item.baiCuaToi),
        }];
      }),
    ).sort((left, right) => left.deadline.getTime() - right.deadline.getTime()),
    [classes],
  );
  const upcomingStudentDeadlines = deadlineEvents.filter((event) =>
    event.deadline.getTime() >= now && !event.studentSubmitted,
  );
  const upcomingTeacherDeadlines = deadlineEvents.filter((event) => {
    const remaining = event.deadline.getTime() - now;
    return remaining > 0 && remaining <= 7 * 24 * 60 * 60 * 1000;
  });
  const eventsByDate = useMemo(() => {
    const grouped = new Map<string, DeadlineCalendarEvent[]>();
    for (const event of deadlineEvents) {
      const key = dateKey(event.deadline);
      grouped.set(key, [...(grouped.get(key) ?? []), event]);
    }
    return grouped;
  }, [deadlineEvents]);
  const days = useMemo(() => calendarDates(month), [month]);
  const selectedDayEvents = eventsByDate.get(selectedDate) ?? [];
  const monthLabel = month.toLocaleDateString("vi-VN", { month: "long", year: "numeric" });
  const selectedDateLabel = new Date(`${selectedDate}T00:00:00`).toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  function changeMonth(offset: number) {
    const nextMonth = new Date(month.getFullYear(), month.getMonth() + offset, 1);
    setMonth(nextMonth);
    setSelectedDate(dateKey(nextMonth));
  }

  function startExtension(event: DeadlineCalendarEvent) {
    if (event.deadline.getTime() <= now) {
      setCalendarMessage("Bài tập đã đến hạn nên không thể gia hạn.");
      return;
    }
    setCalendarMessage("");
    setExtensionError("");
    setNewDeadline("");
    setExtendingEvent(event);
  }

  async function saveExtension(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!extendingEvent || extensionSaving) return;
    const validationMessage = deadlineExtensionValidationMessage(
      newDeadline,
      extendingEvent.deadline,
    );
    if (!newDeadline) {
      setExtensionError("Chọn hạn nộp mới để tiếp tục.");
      return;
    }
    if (validationMessage) {
      setExtensionError(validationMessage);
      return;
    }

    setExtensionSaving(true);
    setExtensionError("");
    const { classroom, assignment } = extendingEvent;
    try {
      await extendAssignmentDeadline(classroom.id, assignment.id, newDeadline);
      setExtendingEvent(null);
      setNewDeadline("");
      const successMessage = `Đã gia hạn "${assignment.tieuDe}" đến ${formatDeadline(newDeadline)}.`;
      setCalendarMessage(successMessage);
      try {
        await onRefresh();
      } catch (cause) {
        const detail = cause instanceof Error ? cause.message : "Không thể làm mới dữ liệu.";
        setCalendarMessage(`${successMessage} Lịch chưa được làm mới: ${detail}`);
      }
    } catch (cause) {
      setExtensionError(cause instanceof Error ? cause.message : "Không thể gia hạn bài tập.");
    } finally {
      setExtensionSaving(false);
    }
  }

  return (
    <section className="learning-overview">
      {error && <div className="class-error" role="alert">{error}</div>}
      {loading ? (
        <div className="learning-overview-loading"><span /> Đang tải dữ liệu lớp học...</div>
      ) : (
        <>
          <div className="learning-overview-metrics">
            <article><span className="learning-metric-icon metric-purple"><Icon name="calendar" size={18} /></span><div><strong>{classes.length}</strong><span>{isTeacher ? "Lớp đang quản lý" : "Lớp đang tham gia"}</span></div></article>
            {isTeacher ? (
              <>
                <article><span className="learning-metric-icon metric-blue"><Icon name="upload" size={18} /></span><div><strong>{classes.reduce((total, item) => total + item.assignments.reduce((count, assignment) => count + assignment.baiNop.length, 0), 0)}</strong><span>Lượt nộp bài</span></div></article>
                <article><span className="learning-metric-icon metric-orange"><Icon name="users" size={18} /></span><div><strong>{classes.reduce((total, item) => total + item.assignments.reduce((count, assignment) => count + Math.max(0, item.classroom.soHocSinh - assignment.baiNop.length), 0), 0)}</strong><span>Lượt chưa nộp</span></div></article>
                <article><span className="learning-metric-icon metric-green"><Icon name="chart" size={18} /></span><div><strong>{(() => {
                  const scores = classes.flatMap((item) => item.assignments.flatMap((assignment) => assignment.baiNop.map((submission) => submission.diem).filter((score): score is number => score !== null)));
                  return scores.length ? `${(scores.reduce((sum, score) => sum + score, 0) / scores.length).toFixed(1)}/10` : "—";
                })()}</strong><span>Điểm trung bình</span></div></article>
              </>
            ) : (
              <>
                <article><span className="learning-metric-icon metric-blue"><Icon name="upload" size={18} /></span><div><strong>{classes.reduce((total, item) => total + item.assignments.filter((assignment) => assignment.baiNop.some((submission) => submission.baiCuaToi)).length, 0)}</strong><span>Bài đã nộp</span></div></article>
                <article><span className="learning-metric-icon metric-orange"><Icon name="calendar" size={18} /></span><div><strong>{upcomingStudentDeadlines.length}</strong><span>Sắp đến hạn cần nộp</span></div></article>
                <article><span className="learning-metric-icon metric-green"><Icon name="chart" size={18} /></span><div><strong>{(() => {
                  const scores = classes.flatMap((item) => item.assignments.flatMap((assignment) => assignment.baiNop.filter((submission) => submission.baiCuaToi && submission.diem !== null).map((submission) => submission.diem!)));
                  return scores.length ? `${(scores.reduce((sum, score) => sum + score, 0) / scores.length).toFixed(1)}/10` : "—";
                })()}</strong><span>Điểm trung bình</span></div></article>
              </>
            )}
          </div>

          <section className="panel learning-section deadline-calendar-section">
            <div className="learning-section-heading">
              <div>
                <h2>Lịch hạn nộp bài tập</h2>
                <p>{isTeacher ? "Theo dõi hạn nộp và gia hạn bài tập trước khi đến hạn." : "Theo dõi lịch nộp và trạng thái bài tập của bạn."}</p>
              </div>
              <span>{deadlineEvents.length} bài tập</span>
            </div>
            {calendarMessage && <div className="deadline-calendar-message" role="status">{calendarMessage}</div>}
            {isTeacher && (
              <section className="deadline-teacher-notice" aria-label="Thông báo hạn nộp">
                <div className="deadline-teacher-notice-heading">
                  <strong>Thông báo hạn nộp</strong>
                  <span>{upcomingTeacherDeadlines.length} bài trong 7 ngày tới</span>
                </div>
                {upcomingTeacherDeadlines.length ? (
                  <div className="deadline-teacher-notice-list">
                    {upcomingTeacherDeadlines.slice(0, 4).map((event) => (
                      <article key={`${event.classroom.id}-${event.assignment.id}`}>
                        <div>
                          <strong>{event.assignment.tieuDe}</strong>
                          <small>{event.classroom.tenLop} · {formatDeadline(event.assignment.hanNop!)}</small>
                        </div>
                        <button className="button button-secondary" type="button" onClick={() => startExtension(event)}>
                          Gia hạn
                        </button>
                      </article>
                    ))}
                    {upcomingTeacherDeadlines.length > 4 && (
                      <small className="deadline-teacher-notice-more">
                        Còn {upcomingTeacherDeadlines.length - 4} bài khác trong lịch.
                      </small>
                    )}
                  </div>
                ) : (
                  <p>Hiện không có bài tập đến hạn trong 7 ngày tới.</p>
                )}
              </section>
            )}
            <div className="deadline-calendar-content">
              <div className="deadline-calendar-month">
                <div className="deadline-calendar-month-nav">
                  <button type="button" aria-label="Tháng trước" onClick={() => changeMonth(-1)}>
                    <Icon name="chevron" size={15} className="deadline-calendar-previous" />
                  </button>
                  <strong>{monthLabel}</strong>
                  <button type="button" aria-label="Tháng sau" onClick={() => changeMonth(1)}>
                    <Icon name="chevron" size={15} />
                  </button>
                </div>
                <div className="deadline-calendar-weekdays" aria-hidden="true">
                  {WEEKDAYS.map((weekday) => <span key={weekday}>{weekday}</span>)}
                </div>
                <div className="deadline-calendar-days">
                  {days.map((day) => {
                    const key = dateKey(day);
                    const eventCount = eventsByDate.get(key)?.length ?? 0;
                    const isCurrentMonth = day.getMonth() === month.getMonth();
                    const isToday = key === dateKey(new Date());
                    const isSelected = key === selectedDate;
                    return (
                      <button
                        className={`deadline-calendar-day${isCurrentMonth ? "" : " deadline-calendar-day-outside"}${isToday ? " deadline-calendar-day-today" : ""}${isSelected ? " deadline-calendar-day-selected" : ""}${eventCount ? " deadline-calendar-day-has-events" : ""}`}
                        key={key}
                        type="button"
                        aria-pressed={isSelected}
                        aria-label={`${day.toLocaleDateString("vi-VN", { dateStyle: "full" })}${eventCount ? `, ${eventCount} hạn nộp` : ""}`}
                        onClick={() => setSelectedDate(key)}
                      >
                        <span className="deadline-calendar-day-number">{day.getDate()}</span>
                        {eventCount > 0 && <span className="deadline-calendar-day-count">{eventCount}</span>}
                      </button>
                    );
                  })}
                </div>
              </div>
              <aside className="deadline-calendar-details" aria-live="polite">
                <h3>{selectedDateLabel}</h3>
                {selectedDayEvents.length ? (
                  <div className="deadline-calendar-event-list">
                    {selectedDayEvents.map((event) => {
                      const isPastDeadline = event.deadline.getTime() <= now;
                      return (
                        <article className="deadline-calendar-event" key={`${event.classroom.id}-${event.assignment.id}`}>
                          <div className="deadline-calendar-event-heading">
                            <strong>{event.assignment.tieuDe}</strong>
                            <span className={isTeacher
                              ? isPastDeadline ? "deadline-event-expired" : "deadline-event-upcoming"
                              : event.studentSubmitted ? "deadline-event-submitted" : "deadline-event-pending"}
                            >
                              {isTeacher
                                ? isPastDeadline ? "Đã đến hạn" : "Sắp đến hạn"
                                : event.studentSubmitted ? "Đã nộp" : "Chưa nộp"}
                            </span>
                          </div>
                          <small>{event.classroom.tenLop} · Hạn {formatDeadline(event.assignment.hanNop!)}</small>
                          {isTeacher && (
                            <small>{event.assignment.baiNop.length}/{event.classroom.soHocSinh} học sinh đã nộp</small>
                          )}
                          <div className="deadline-calendar-event-actions">
                            <button
                              className="button button-secondary"
                              type="button"
                              onClick={() => onOpenClass(event.classroom.id, event.assignment.id)}
                            >
                              {isTeacher ? "Mở lớp" : "Mở bài tập"}
                            </button>
                            {isTeacher && !isPastDeadline && (
                              <button className="button button-primary" type="button" onClick={() => startExtension(event)}>
                                Gia hạn
                              </button>
                            )}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                ) : (
                  <div className="class-empty-state">Không có bài tập đến hạn trong ngày này.</div>
                )}
              </aside>
            </div>
          </section>

          {isTeacher ? (
            <section className="panel learning-section">
              <div className="learning-section-heading"><div><h2>Lớp học hoạt động gần đây</h2><p>Theo dõi tình hình nộp bài và kết quả chấm theo từng lớp.</p></div><span>{recentClasses.length} lớp</span></div>
              {recentClasses.length ? (
                <div className="learning-class-grid">
                  {recentClasses.map(({ classroom, assignments }) => {
                    const submitted = assignments.reduce((total, assignment) => total + assignment.baiNop.length, 0);
                    const expected = assignments.length * classroom.soHocSinh;
                    const scores = assignments.flatMap((assignment) => assignment.baiNop.map((submission) => submission.diem).filter((score): score is number => score !== null));
                    const average = scores.length ? (scores.reduce((sum, score) => sum + score, 0) / scores.length).toFixed(1) : "—";
                    return (
                      <button className="learning-class-card" key={classroom.id} onClick={() => onOpenClass(classroom.id)}>
                        <div className="learning-class-card-top"><span className="learning-class-avatar"><Icon name="calendar" size={17} /></span><span className="class-detail-kicker">{classroom.maLop}</span><Icon name="chevron" size={14} /></div>
                        <strong>{classroom.tenLop}</strong>
                        <span className="learning-class-meta">{classroom.soHocSinh} học sinh · {assignments.length} bài tập</span>
                        <div className="learning-class-stats"><span><b>{submitted}</b> lượt nộp</span><span><b>{Math.max(0, expected - submitted)}</b> chưa nộp</span><span><b>{average}</b> TB</span></div>
                      </button>
                    );
                  })}
                </div>
              ) : <div className="class-empty-state">Bạn chưa có lớp học. Tạo lớp để bắt đầu giao bài và theo dõi tiến độ.</div>}
            </section>
          ) : (
            <>
              <section className="panel learning-section">
                <div className="learning-section-heading"><div><h2>Kết quả theo lớp</h2><p>Điểm trung bình dựa trên các bài đã được giáo viên chấm.</p></div><span>{classes.length} lớp</span></div>
                {classes.length ? (
                  <div className="student-class-results">
                    {classes.map(({ classroom, assignments }) => {
                      const submissions = assignments.flatMap((assignment) => assignment.baiNop.filter((submission) => submission.baiCuaToi));
                      const scores = submissions.map((submission) => submission.diem).filter((score): score is number => score !== null);
                      const average = scores.length ? (scores.reduce((sum, score) => sum + score, 0) / scores.length).toFixed(1) : "—";
                      return <button className="student-class-result" key={classroom.id} onClick={() => onOpenClass(classroom.id)}><span><strong>{classroom.tenLop}</strong><small>{classroom.maLop} · {submissions.length}/{assignments.length} bài đã nộp</small></span><b>{average}<small>{average === "—" ? "Chưa có điểm" : "/10"}</small></b><Icon name="chevron" size={14} /></button>;
                    })}
                  </div>
                ) : <div className="class-empty-state">Bạn chưa tham gia lớp học nào.</div>}
              </section>
            </>
          )}
          {extendingEvent && (
            <div
              className="modal-backdrop"
              onMouseDown={(event) => {
                if (!extensionSaving && event.target === event.currentTarget) {
                  setExtendingEvent(null);
                  setExtensionError("");
                }
              }}
            >
              <section className="member-modal deadline-extension-modal" role="dialog" aria-modal="true" aria-labelledby="deadline-extension-title">
                <div className="modal-heading">
                  <div>
                    <span className="modal-icon"><Icon name="calendar" size={19} /></span>
                    <div>
                      <h2 id="deadline-extension-title">Gia hạn bài tập</h2>
                      <p>{extendingEvent.assignment.tieuDe} · {extendingEvent.classroom.tenLop}</p>
                    </div>
                  </div>
                  <button
                    className="subtle-icon-button"
                    type="button"
                    aria-label="Đóng"
                    disabled={extensionSaving}
                    onClick={() => {
                      setExtendingEvent(null);
                      setExtensionError("");
                    }}
                  >
                    <Icon name="close" />
                  </button>
                </div>
                <p className="deadline-extension-current">
                  Hạn hiện tại: {formatDeadline(extendingEvent.assignment.hanNop!)}
                </p>
                {extensionError && <div className="class-error" role="alert">{extensionError}</div>}
                <form onSubmit={(event) => void saveExtension(event)}>
                  <label>
                    Hạn nộp mới
                    <input
                      name="hanNop"
                      type="datetime-local"
                      min={deadlineExtensionMin(extendingEvent.deadline)}
                      value={newDeadline}
                      required
                      onChange={(event) => setNewDeadline(event.currentTarget.value)}
                      onInvalid={(event) => {
                        if (event.currentTarget.validity.valueMissing) {
                          setExtensionError("Chọn hạn nộp mới để tiếp tục.");
                        } else if (event.currentTarget.validity.rangeUnderflow) {
                          setExtensionError("Hạn mới phải sau hạn hiện tại.");
                        }
                      }}
                    />
                  </label>
                  <p className="password-help">Chỉ có thể gia hạn trước hạn hiện tại; hạn mới phải muộn hơn hạn cũ.</p>
                  <div className="modal-actions">
                    <button
                      type="button"
                      className="button button-secondary"
                      disabled={extensionSaving}
                      onClick={() => {
                        setExtendingEvent(null);
                        setExtensionError("");
                      }}
                    >
                      Hủy
                    </button>
                    <button type="submit" className="button button-primary" disabled={extensionSaving}>
                      {extensionSaving && <span className="button-spinner" />}
                      {extensionSaving ? "Đang gia hạn..." : "Xác nhận gia hạn"}
                    </button>
                  </div>
                </form>
              </section>
            </div>
          )}
        </>
      )}
    </section>
  );
}
