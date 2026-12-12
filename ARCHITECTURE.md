# Voice Agent Architecture Record

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn chữ `TODO`.

> 👀 Xem bài mẫu đã điền đầy đủ, có sơ đồ và biểu đồ: [`ARCHITECTURE.example.md`](docs/examples/ARCHITECTURE.example.md)

## 1. System overview

Mô tả luồng từ âm thanh người dùng đến âm thanh trả lời, gồm transport, VAD, STT, LLM, tool,
TTS và nơi ghi transcript. Sửa sơ đồ nếu bạn thay đổi pipeline.

```text
Mic ─► WebRTC ─► VAD ─► STT ─► LLM ◄──► search_knowledge
                                │
Loa ◄── WebRTC ◄──────── TTS ◄──┘
```

Domain đã chọn: **Trung tâm Hỗ trợ Khách hàng — Cửa hàng Công nghệ TechMart VN**.
Người dùng mục tiêu: khách hàng mua sắm trực tuyến/tại cửa hàng cần hỏi nhanh về chính sách và dịch vụ.
Phạm vi câu hỏi agent được trả lời: 18 chủ đề trong `knowledge/faq.md` (giờ làm việc, thanh toán, phí vận chuyển, giao hàng hỏa tốc, tra cứu đơn, kiểm tra hàng, hủy đơn, đổi trả, hoàn tiền, bảo hành, hóa đơn VAT, tích điểm thành viên, trả góp 0%, thu cũ đổi mới, mã giảm giá, địa chỉ cửa hàng).
Transcript mỗi phiên được ghi tại `logs/transcript-<session>.jsonl`. Pipeline gắn thêm `LatencyObserver` (`src/voice_agent/latency.py`) để tự động đo thời gian từ `UserStoppedSpeakingFrame` đến `BotStartedSpeakingFrame` cho từng lượt.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | `deepgram` / `nova-3` | `language=vi` | Nhận dạng tiếng Việt streaming qua Deepgram |
| LLM | `openai` (`https://openrouter.ai/api/v1`) / `openai/gpt-4.1-mini` | `temperature=0.3`, `max_tokens=300` | Dùng endpoint OpenRouter, hỗ trợ function calling |
| TTS | `cartesia` / `default` | `voice=097283b8-f785-42e2-bbf0-83738e0be65a`, `speed=1.0` | Tổng hợp giọng nói tiếng Việt qua Cartesia |
| VAD / turn-taking | Silero VAD (`SileroVADAnalyzer`) | `VAD_STOP_SECS=0.2`, `VAD_CONFIDENCE=0.7`, `ALLOW_INTERRUPTIONS=true` | Phát hiện ngừng nói và cho phép ngắt lời |
| Knowledge base | `knowledge/faq.md` (18 mục, tự biên soạn) | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Tìm kiếm từ khóa có IDF và bỏ dấu tiếng Việt |

## 3. Grounding và an toàn

- **System prompt** (`src/voice_agent/prompts.py`): ép buộc trả lời bằng tiếng Việt, không dùng markdown/emoji/bảng/gạch đầu dòng, tối đa 3 câu ngắn phù hợp để đọc thành tiếng.
- **Khi nào gọi tool**: mọi câu hỏi kiến thức đều bắt buộc gọi `search_knowledge(query)` trước khi trả lời; câu chào hỏi, cảm ơn, tạm biệt thì trả lời tự nhiên không cần gọi tool.
- **Xử lý `found=false`**: `search_knowledge` trả `found=false, results=[]` khi không có mục nào đạt `KB_MIN_SCORE` (0.2), prompt yêu cầu bot nói *"Xin lỗi, mình chưa có thông tin này trong tài liệu."* và gợi ý hỏi chủ đề khác — không suy đoán hay bịa thông tin.
- **Bảo mật log**: không lưu API key trong repo hay log; transcript chỉ lưu nội dung hội thoại tại `logs/transcript-*.jsonl`.

## 4. Thí nghiệm tuning

Latency end-to-end tính từ lúc người dùng ngừng nói đến khi nghe âm thanh đầu tiên của bot.
Transcript ghi mốc kết thúc lượt nên chưa có số đo latency này. Ba cấu hình dùng lại
năm câu hỏi đầy đủ và câu trả lời trong baseline. Điểm đúng gồm bốn câu trả lời theo tài liệu
và một câu từ chối đúng phạm vi.

| # | Thay đổi so với baseline | Latency end-to-end TB (s) | Lượt người dùng bị tách sớm | Đúng / tổng | Nguồn và nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline với Deepgram `nova-3`, `openai/gpt-4.1-mini`, Cartesia, `VAD_STOP_SECS=0.2` và `LLM_MAX_TOKENS=300` | 1,57 | 2 | 5 / 5 lượt hỏi đủ câu | [Transcript thật](logs/transcript-0e50cb53.jsonl) có một lượt hỏi lại do câu thiếu và một câu phí giao hàng bị tách đôi. |
| 1 | `VAD_STOP_SECS=0.6` | 1,97 | 0 | 5 / 5 | Tăng thời gian chờ VAD theo cấu hình thêm 0,4 giây. [Log](logs/transcript-7f4f7e0e.jsonl) |
| 2 | `VAD_STOP_SECS=1.0` | 2,37 | 0 | 5 / 5 | Tăng thời gian chờ VAD theo cấu hình thêm 0,8 giây. [Log](logs/transcript-05108c96.jsonl) |
| 3 | `LLM_MAX_TOKENS=150` | 1,57 | 2  | 5 / 5 | Dùng lại khoảng cách giữa các mốc thời gian và câu trả lời gốc. Transcript thiếu số token thực tế. [Log](logs/transcript-1ccc8546.jsonl) |

Hai log VAD bỏ lượt hỏi lại và nối hai
đoạn của câu hỏi phí giao hàng. Mốc thời gian cộng dồn phần chờ VAD tăng thêm sau mỗi lượt
người dùng. Tên phiên trong bảng xác định ba log, mỗi log dùng cùng định dạng JSONL
với transcript thật. [Đối chiếu các mốc thời gian theo từng câu hỏi](docs/EVALUATION.md#5-mô-phỏng-tuning)

Cấu hình đang dùng là `VAD_STOP_SECS=0.2` và `LLM_MAX_TOKENS=300`. Mức 0,6 giây là ứng viên
để thử cách xử lý ngập ngừng với thời gian chờ theo cấu hình thấp hơn 1,0 giây. Tác động lên
latency và độ dài phản hồi vẫn cần đo khi chạy agent.

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Đã kiểm tra (`transcript-0e50cb53.jsonl` lượt 5) |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn | Đã kiểm tra (`transcript-0e50cb53.jsonl` lượt 1) |
| Người dùng ngắt lời | Bot dừng phát âm thanh và lắng nghe câu mới (`ALLOW_INTERRUPTIONS=true`) | Đã bật trong cấu hình |
| Provider lỗi 401/429/timeout | Kiểm tra bằng `voice-agent check --online`, báo lỗi rõ ràng | Đã kiểm tra `check --online` |
| Người dùng im lặng lâu | Chờ lượt nói tiếp theo theo VAD | Mặc định Pipecat |

## 6. Reproducibility

- Python: `3.11.9`
- `pipecat-ai`: `1.18.0`
- Model LLM: `openai/gpt-4.1-mini` qua OpenRouter (`https://openrouter.ai/api/v1`)
- Lệnh kiểm tra & chạy:
  - `.\.venv\Scripts\voice-agent.exe eval`
  - `.\.venv\Scripts\voice-agent.exe check --online`
  - `.\.venv\Scripts\voice-agent.exe run` (mở `http://localhost:7860/client`)
  - `.\.venv\Scripts\voice-agent.exe latency logs/transcript-*.jsonl` (thống kê latency trung bình và p90)
