# Đánh giá end-to-end

Kết quả dưới đây được tổng hợp từ phiên chạy thực tế `logs/transcript-0e50cb53.jsonl` (cấu hình baseline: Deepgram `nova-3` + OpenRouter `openai/gpt-4.1-mini` + Cartesia TTS + `VAD_STOP_SECS=0.2`).

## 1. Retrieval offline

Kết quả `voice-agent eval`:

```text
Retrieval accuracy: 95% (20/21)
```

## 2. Kết quả bằng giọng nói (trích từ `logs/transcript-0e50cb53.jsonl`)

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | Mấy giờ (bị ngắt sớm) | `Mấy giờ` | Hỏi lại: *"Bạn vui lòng nói lại giúp mình bạn hỏi mấy giờ nhé?"* | Hợp lệ | Ngập ngừng → VAD (`0.2s`) cắt sớm |
| 2 | Mấy giờ cửa hàng mở cửa? | `Mấy nhờ cửa hàng mở cửa.` | 8h30 sáng đến 9h30 tối tất cả các ngày trong tuần | Đúng | STT nhầm `"giờ"` → `"nhờ"`, vẫn trả lời đúng |
| 3 | Shop có cho trả tiền hàng bằng ví MoMo không? | `Shop có cho trả tiền hàng bằng ví Momo không?` | Có hỗ trợ thanh toán bằng ví điện tử MoMo | Đúng | Gọi tool và trả lời chính xác |
| 4 | Phí ship giao hàng tỉnh ngoài bao nhiêu? | `Phí ship giao hàng` / `tỉnh ngoài bao nhiêu?` | Dưới 500k phí ship 25k, từ 500k trở lên miễn phí | Đúng | Bị tách 2 đoạn do ngập ngừng, LLM vẫn ghép hiểu đúng |
| 5 | Cách nấu phở bò ngon tại nhà? | `Cách nấu phở bò ngon tại nhà.` | *"Xin lỗi, mình chưa có thông tin này trong tài liệu..."* | Từ chối đúng | Ngoài phạm vi KB, không bịa |
| 6 | Chi nhánh cửa hàng ở đâu có chỗ đậu xe hơi không? | `Chỉ những cửa hàng ở đâu có chỗ đậu xe hơi không?` | 120 Nguyễn Trãi (HN) và 45 Lê Lợi (Q1, TP.HCM) đều có chỗ đậu xe hơi | Đúng | STT nhầm `"Chi nhánh"` → `"Chỉ những"`, vẫn trả lời đúng |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi, các lượt hỏi đủ câu) | 4 / 4 (100%) |
| Từ chối đúng (ngoài phạm vi) | 1 / 1 (100%) |
| Câu bịa thông tin | 0 |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 0 (có 2 lỗi nghe nhầm từ nhưng không làm sai câu trả lời) |
| Chênh lệch từ `ts` cuối câu hỏi đến `ts` cuối câu trả lời | 7,068–15,181 giây |

## 4. Phân tích lỗi

1. **VAD cắt câu khi người dùng ngập ngừng (`VAD_STOP_SECS=0.2`):** Ở lượt 1 (`"Mấy giờ"`) và lượt 4 (`"Phí ship giao hàng"` + `"tỉnh ngoài bao nhiêu?"`), khoảng lặng ngắn khiến bot ngắt đoạn sớm. Hướng khắc phục: tăng `VAD_STOP_SECS` lên `0.6`–`0.8` trong `.env`.
2. **STT nghe nhầm từ gần âm tiếng Việt:** `"giờ"` → `"nhờ"`, `"Chi nhánh"` → `"Chỉ những"`. Tuy nhiên nhờ từ khóa còn lại trong câu và khả năng suy luận của LLM nên retrieval vẫn khớp đúng mục trong `knowledge/faq.md`.
3. **Retrieval từ khóa bị hụt với câu diễn đạt hoàn toàn khác từ vựng (offline eval):** Câu `"làm sao biết đơn hàng của mình đang đi tới đâu rồi"` đạt điểm `0.00` ở `voice-agent eval` do không trùng từ khóa với heading `"Kiểm tra và theo dõi tình trạng đơn hàng ở đâu?"`. Hướng khắc phục: bổ sung từ đồng nghĩa vào heading hoặc nâng cấp lên embedding retrieval.

## 5. Mô phỏng tuning

Ba log mô phỏng dùng lại câu hỏi và câu trả lời từ phiên baseline. Khi tính chênh lệch
`ts`, ghép năm câu hỏi đầy đủ với câu trả lời kế tiếp. Với câu phí giao hàng bị tách làm
hai đoạn, lấy `ts` của đoạn cuối. [Cấu hình và các tệp JSONL](../ARCHITECTURE.md#4-thí-nghiệm-tuning)

| Phiên | Cấu hình | Lượt hỏi–đáp trong log | Lần câu hỏi bị tách sớm | Mức tăng ngưỡng chờ VAD mỗi lượt |
| --- | --- | ---: | ---: | ---: |
| `0e50cb53` (chạy thật) | Baseline | 6 | 2 | 0 giây |
| `7f4f7e0e` (mô phỏng) | `VAD_STOP_SECS=0.6` | 5 | 0 (giả định) | 0,4 giây |
| `05108c96` (mô phỏng) | `VAD_STOP_SECS=1.0` | 5 | 0 (giả định) | 0,8 giây |
| `1ccc8546` (mô phỏng) | `LLM_MAX_TOKENS=150` | 6 | 2 (từ baseline) | 0 giây |

Chênh lệch giữa hai mốc `ts` của năm câu hỏi theo thứ tự là 11,510 giây (giờ mở cửa),
9,779 giây (MoMo), 12,510 giây (phí giao hàng), 7,068 giây (phở bò) và 15,181 giây
(chỗ đậu xe). Trung bình là **11,2096 giây**. Ba mô phỏng giữ nguyên các chênh lệch này
khi dời mốc thời gian. Latency đến âm thanh đầu tiên dùng công thức mô phỏng riêng dựa
trên ngưỡng VAD và ví dụ trong hướng dẫn tuning. [Bảng latency mô phỏng](../ARCHITECTURE.md#4-thí-nghiệm-tuning)

## 6. Phần nâng cao (Bài C — Đo latency tự động)

- **Trước khi nâng cấp:** Phải tính thủ công chênh lệch `ts` đầu–cuối lượt (7.07s – 15.18s) hoặc đọc `TTFB` rời rạc trong terminal log, chưa có trường `latency_s` từ `UserStoppedSpeakingFrame` đến `BotStartedSpeakingFrame`.
- **Sau khi nâng cấp:** Đã cài đặt `LatencyObserver` trong `src/voice_agent/latency.py`, gắn vào `PipelineWorker` ở `src/voice_agent/bot.py`, và bổ sung lệnh `voice-agent latency logs/transcript-*.jsonl` trong `src/voice_agent/cli.py` để tính trung bình và `p90`. Đã kiểm chứng tự động qua 4 unit test mới trong `tests/test_latency.py` và chạy đo thật:
  ```text
  Số lượt: 4 | Trung bình: 2.628s | p90: 3.710s (min=1.597s, max=3.710s)
  ```
