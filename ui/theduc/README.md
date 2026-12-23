This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

## Backend API

Start the Spring Boot API on `http://localhost:8080`. The dashboard first requires a backend login with an existing teacher or student account.

The UI uses `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8080/api`). The backend uses an HttpOnly session cookie and CSRF tokens for user-management requests; audit fields use the authenticated user's ID.

New users receive a random 12–18 character temporary password, shown once after creation. Existing passwordless accounts must be initialized with the backend's `app.auth.legacy-password-export-path` option; see [the backend API guide](../../ai/HELP.md). Users are required to change temporary passwords at first sign-in. Passwords are stored as PBKDF2-HMAC-SHA256 hashes.

New student accounts get an email generated from their Vietnamese name in the `hau.com.vn` domain, with an incrementing number to avoid existing addresses. Student birth dates cannot be in the future.

Tables show at most 20 rows per page and use row order (STT) instead of exposing database IDs.

The **Lớp học** section uses backend-managed classes and video assignments. Teachers can enroll any number of students using a picker searchable by name, student ID, or email, upload assignment videos, review submissions, and grade them from 0 to 10. Students can submit/resubmit videos and view submissions from classmates in the same class. Assignment and submission uploads are limited to 100 MB each and stored by the backend in `VIDEO_STORAGE_DIR` (default `ai/data/videos`); configure persistent storage before deployment.

Teachers can also use **Chấm toàn lớp** to open a separate gradebook with one tab per assignment. Each tab shows that assignment's sample video above the full class roster, including submission videos and editable scores. Missing submissions default to 0. A single confirmation dialog saves the scores for the entire class for the selected assignment; missing-work grades are stored without creating fake video submissions, and a later student submission clears that grade so it can be reviewed normally.

Teachers can export an individual assignment's results from its assignment card or export all class results in one Excel workbook with a separate worksheet for each assignment. Export sheets keep the student code and name, submission status and date, teacher score and feedback, plus the AI score and movement pass count; verbose AI diagnostics and contact details are omitted for readability.

New assignments contain exactly 5 movements. The teacher uploads the sample video for a preview analysis, then can watch it, adjust each segment's start/end time, and confirm the boundaries before creating the assignment. Preview uploads are temporary and deleted after analysis. On confirmation, the sample is uploaded again and the backend validates and saves the confirmed segments. Use a clear, full-body video with movements performed in order.

When a student submits or resubmits a video, the backend aligns its full pose sequence with the reference video, compares corresponding movement windows, and saves a per-movement result. Each movement is worth an equal share of 10 points. The labeled five-movement reference `source3/mau_11111.mp4` uses its existing per-movement classifier only when the uploaded reference has the same SHA-256 fingerprint. References matching the nine unique videos in `source-final/ok_11111_1.mp4` through `ok_11111_10.mp4` use the separate `source_final_calibration.json` model, trained from the adjacent 0/1 checklist. The `_3` and `_10` files are byte-identical. That model reproduces all 29 labeled checklist video codes in-sample; leave-one-video-out testing matched 129/145 individual movement labels and 13/29 complete video codes, so additional labeled videos are needed before treating it as general-purpose. Other references retain the general scoring rule. Results include each movement's similarity and awarded points. Both students and teachers can review every movement; teachers can also request a new analysis via `POST /api/lop-hoc/{lopHocId}/bai-tap/{baiTapId}/bai-nop/{baiNopId}/ai-danh-gia` (teacher session and CSRF token required). AI feedback is a suggestion and never replaces the teacher's manual grade. An AI failure does not discard a submission and is shown so the teacher can retry.

The analyzer compares pose angles for knees, hips, shoulders, and elbows; it labels movements “Động tác 1…5” and does not identify exercise names. Video framing, occluded joints, or unclear transitions can affect alignment and scores, so teachers and students should review the per-movement explanations. The initial calibration covers one five-movement routine and is not evidence that every exercise is classified perfectly; add more correctly labeled videos before extending calibration to other references. Install Python 3.9–3.12 and the packages in `requirements-ai.txt`, then configure `AI_PYTHON_EXECUTABLE` and `AI_SCORING_SCRIPT_PATH` for the backend environment if the defaults (`python` and `../mvp_scoring.py`) do not apply.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
