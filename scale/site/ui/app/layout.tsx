import "pretendard/dist/web/variable/pretendardvariable.css";
import "./style.css";
import "./field.css";
export const metadata = {
  title: "Five Whys AI | AI 장애 조사",
  description: "로그, 배포 이력과 장애 보고서에 근거한 AI 장애 조사 플랫폼",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
