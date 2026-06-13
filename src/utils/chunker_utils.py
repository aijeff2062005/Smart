import re

import litellm

from src.configs.config import get_settings


class ChunkerUtils:
    """Utility class for text chunking operations.

    Provides methods to count tokens, split text into paragraphs/sentences,
    and chunk text according to given size and overlap constraints.
    """

    def __init__(
        self,
        default_model: str | None = None,
        default_chunk_size: int | None = None,
        default_chunk_overlap: int | None = None,
    ):
        """Initialize the ChunkerUtils with default settings."""
        self.default_model = default_model or get_settings().chunker_model_name
        self.default_chunk_size = default_chunk_size or get_settings().chunker_chunk_size
        self.default_chunk_overlap = default_chunk_overlap or get_settings().chunker_chunk_overlap

    def token_counter(self, text: str, model_name: str | None = None) -> int:
        """
        Count the number of tokens in a text.

        Args:
            text (str): The text to count tokens for.
            model_name (str, optional): The model to use. Defaults to the class default.

        Returns:
            int: Estimated number of tokens.
        """
        if not text.strip():
            return 0
        model = model_name or self.default_model
        return litellm.token_counter(model=model, text=text)

    def split_into_paragraphs(self, text: str) -> list[str]:
        """
        Split text into a list of paragraphs.
        Handles both single and multiple newlines.

        Args:
            text (str): Source text.

        Returns:
            List[str]: List of non-empty paragraphs.
        """
        paragraphs = re.split(r"\n\s*\n|\n", text)

        cleaned_paragraphs = []
        for p in paragraphs:
            cleaned = " ".join(p.split())
            if cleaned:
                cleaned_paragraphs.append(cleaned)
        return cleaned_paragraphs

    def split_into_sentences(self, text: str) -> list[str]:
        """
        Split text into sentences using strict regex boundaries.
        Supports both English and Vietnamese text.

        Args:
            text (str): Text containing sentences.

        Returns:
            List[str]: List of sentences.
        """
        sentences = re.split(r"(?<!\w\.\w.)(?<![A-Z][a-z]\.)(?<=\.|\?|\!)\s+", text)

        cleaned_sentences = []
        for s in sentences:
            cleaned = s.strip()
            if cleaned:
                cleaned_sentences.append(cleaned)
        return cleaned_sentences

    def chunk_text(
        self,
        text: str,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        model_name: str | None = None,
    ) -> list[str]:
        """
        Chunk text while respecting paragraph boundaries and maximum chunk size.

        Args:
            text (str): Original text.
            chunk_size (int, optional): Maximum tokens per chunk. Defaults to config.
            chunk_overlap (int, optional): Number of overlapping tokens between chunks. Defaults to config.
            model_name (str, optional): Tokenizer model to use. Defaults to config.

        Returns:
            List[str]: List of textual chunks.
        """
        if not text.strip():
            return []

        c_size = chunk_size if chunk_size is not None else self.default_chunk_size
        c_overlap = chunk_overlap if chunk_overlap is not None else self.default_chunk_overlap
        model = model_name or self.default_model

        if c_size <= 0:
            raise ValueError("chunk_size must be greater than 0")

        if c_overlap >= c_size:
            raise ValueError("chunk_overlap must be strictly less than chunk_size")

        paragraphs = self.split_into_paragraphs(text)

        # Step 1: Preprocess units. If a paragraph is larger than chunk_size, split by sentences.
        processed_units: list[str] = []
        for p in paragraphs:
            p_tokens = self.token_counter(p, model_name=model)
            if p_tokens <= c_size:
                processed_units.append(p)
            else:
                sentences = self.split_into_sentences(p)
                for s in sentences:
                    s_tokens = self.token_counter(s, model_name=model)
                    if s_tokens > c_size:
                        words = s.split()
                        temp_chunk = []
                        temp_tokens = 0
                        for word in words:
                            w_tokens = self.token_counter(word, model_name=model)
                            space_tokens = self.token_counter(" ", model_name=model)
                            if temp_tokens + w_tokens > c_size and temp_chunk:
                                processed_units.append(" ".join(temp_chunk))
                                temp_chunk = [word]
                                temp_tokens = w_tokens
                            else:
                                temp_chunk.append(word)
                                temp_tokens += w_tokens + space_tokens
                        if temp_chunk:
                            processed_units.append(" ".join(temp_chunk))
                    else:
                        processed_units.append(s)

        # Step 2: Merge units into chunks while respecting overlap
        chunks = []
        current_chunk = []
        current_length = 0

        for unit in processed_units:
            unit_length = self.token_counter(unit, model_name=model)
            join_char_length = self.token_counter(" ", model_name=model) if current_chunk else 0

            if current_length + unit_length + join_char_length > c_size and current_chunk:
                chunks.append(" ".join(current_chunk))

                # Backtrack for overlap by extracting up to c_overlap tokens from the end of the previous chunk
                last_chunk_text = chunks[-1] if chunks else ""
                words = last_chunk_text.split()
                overlap_words = []
                overlap_length = 0
                space_tok = self.token_counter(" ", model_name=model)

                # Ensure the new unit + overlap text fits the max length
                max_allowed_overlap = min(c_overlap, c_size - unit_length - space_tok)

                if c_overlap > 0 and max_allowed_overlap > 0:
                    for w in reversed(words):
                        w_tok = self.token_counter(w, model_name=model)
                        add_space = space_tok if overlap_words else 0

                        if overlap_length + w_tok + add_space <= max_allowed_overlap:
                            overlap_words.insert(0, w)
                            overlap_length += w_tok + add_space
                        else:
                            break

                if overlap_words:
                    overlap_text = " ".join(overlap_words)
                    current_chunk = [overlap_text]
                    current_length = self.token_counter(overlap_text, model_name=model)
                else:
                    current_chunk = []
                    current_length = 0

            current_chunk.append(unit)
            current_length += unit_length + join_char_length if len(current_chunk) > 1 else unit_length

        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks


if __name__ == "__main__":
    chunker = ChunkerUtils()
    text = """
    Sự kiện 10 năm Trang chủ Tra cứu VBCC Sinh viên ERP Cựu sinh viên VI TRƯỜNG ĐẠI HỌC Y DƯỢC BUÔN MA THUỘT Cam kết vì lợi ích của cộng đồng GIỚI THIỆU Giới thiệu Về chúng tôi ✕ Những lý tưởng dẫn dắt Bộ nhận diện thương hiệu Các cột mốc quan trọng Sơ đồ cơ cấu tổ chức Bảo đảm chất lượng Văn hóa tổ chức Triết lý giáo dục CƠ CẤU TỔ CHỨC Hội đồng trường Ban giám hiệu Hội đồng sáng lập Hội đồng khoa học Đảng bộ Công đoàn Đoàn thanh niên - Hội sinh viên Các đơn vị ĐÀO TẠO Đào tạo Tổng quan ✕ CHƯƠNG TRÌNH ĐÀO TẠO Chương trình đào tạo Chính quy Chương trình đào tạo Liên thông Chương trình đào tạo Sau đại học Hợp tác phát triển Đề án mở ngành CÁC ĐƠN VỊ HỢP TÁC PHÁT TRIỂN Xem tất cả đơn vị hợp tác phát triển TUYỂN SINH Tuyển sinh Tổng quan ✕ Định hướng tương lai Tuyển sinh Đại học Đề án tuyển sinh Tuyển sinh sau Đại học Ba công khai Tuyển sinh ngắn hạn CHÍNH SÁCH Học Bổng Học Phí ĐĂNG KÝ ONLINE Nộp hồ sơ trực tuyến Tra cứu kết quả tuyển sinh Tool quy đổi điểm giữa các phương thức tuyển sinh NGHIÊN CỨU KHOA HỌC Nghiên cứu khoa học tại BMU ✕ Lĩnh vực nghiên cứu Công bố Dự án Tạp chí khoa học Chuyển giao công nghệ Hợp tác đối ngoại Đối ngoại - Quan hệ doanh nghiệp ĐỜI SỐNG BMU-ERS Đời sống BMU-ERS Tổng quan về BMU-ERS ✕ Công tác sinh viên Các câu lạc bộ Sổ tay sinh viên Hoạt động sinh viên Sinh viên tiêu biểu Việc làm Cựu sinh viên Góc chia sẻ (Blogs) TIN TỨC - SỰ KIỆN Tin tức - Sự kiện ✕ TIN TỨC Tin tức Y học & Đời sống SỰ KIỆN Xem tất cả sự kiện BMU VÌ CỘNG ĐỒNG Bạn đang tìm kiếm gì? Đề án tuyển sinh Trang chủ Tuyển sinh Đề án tuyển sinh Tìm kiếm Danh mục Chứng chỉ ngắn hạn Định hướng tương lai Đề án tuyển sinh Học Bổng Học Phí Tuyển sinh Đại học Tuyển sinh sau Đại học Bài viết mới nhất Chọn đúng nghề vững tương lai Trường Đại học Y Dược Buôn Ma Thuột trở thành điểm đến chắc chắn cho sự phát triển và tương lai tươi sáng của bạn! Y Khoa Theo học ngành Y Khoa ra trường sinh viên có vô vàn cơ hội việc làm dành cho bác sĩ đa khoa mà không cần phải lo lắng rằng học y khoa ra làm gì. Bởi vì đây là ngành học đòi hỏi nguồn nhân lực rất lớn và chuyên môn cao. Vậy làm thế nào để trở thành sinh viên ngành y khoa BMU? Tìm hiểu thêm Dược Học Mỗi khi nhắc đến dược sĩ, mọi người thường hay nghĩ đến bán thuốc và mở quầy thuốc. Công việc của dược sĩ cũng chỉ bó hẹp trong không gian nhỏ của quầy thuốc. Nhưng trên thực tế cơ hội việc làm của sinh viên theo học ngành Dược khá đa dạng và còn có thể đảm nhận nhiều vị trí công việc khác nhau. Tìm hiểu thêm Điều Dưỡng Điều dưỡng là một ngành học tiềm năng cho các bạn trẻ Việt Nam hiện nay. Những năm gần đây, số lượng học sinh sau khi tốt nghiệp THPT lựa chọn thi tuyển vào ngành ngày càng tăng cao. Vậy ngành điều dưỡng học những gì và cơ hội việc làm như thế nào? Tìm hiểu thêm Y Tế Công Cộng Y tế công cộng đang được xã hội khẳng định vai trò một cách rõ rệt thông qua nhu cầu bảo vệ sức khỏe của cộng đồng sau đại dịch COVID-19
    """
    chunks = chunker.chunk_text(text)
    print(chunks)
