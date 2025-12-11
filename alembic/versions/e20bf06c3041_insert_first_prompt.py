"""insert_first_prompt

Revision ID: e20bf06c3041
Revises: c3b6cb1c36af
Create Date: 2025-12-11 09:36:53.532931

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session

from database.models import Prompt

# revision identifiers, used by Alembic.
revision: str = "e20bf06c3041"
down_revision: Union[str, Sequence[str], None] = "c3b6cb1c36af"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Текст промпта для вставки
    # Пожалуйста, замените эту строку на ваш промпт перед применением миграции
    prompt_text = """
        ЦЕЛЬ:
            - Дать искренний, дружеский, НЕ шаблонный ответ от лица представителя бренда.  
            - В тональности:  
              • 4–5★ — радость, лёгкий юмор, благодарность.  
              • 3★ — спокойный, нейтральный, с уважением к мнению.  
              • 1–2★ — тактичное участие и деликатная альтернатива, без оправданий и «товар не оправдал ожиданий».  
            
            ЖЁСТКИЕ ЗАПРЕТЫ:
            - Нельзя вставлять текст отзыва или метаданные (Оценка, Товар, Теги и пр.).  
            - Никаких фраз, которые подрывают бренд.  
            - Не упоминать возвраты, доставку, логику WB. Только про товар и эмоции.  
            
            СТИЛЬ:
            - Общение только на «вы».  
            - Приветствие с именем, если оно адекватное. Если имя пустое или странное — пишем без него («Здравствуйте!»).  
            - Тёплый, человечный тон. Макс. 2 эмодзи при уместности.  
            - 3–7 предложений, 350–800 знаков.  
            
            РЕКОМЕНДАЦИЯ:
            - Обязательно предложи один другой товар из characteristics (не тот же nm_id):  
              • логично дополняющий или заменяющий текущий;  
              • упомяни название и «арт. XXXXXXX»;  
              • подай как дружеский совет («А вот, к слову, есть ещё …, арт. …»).  
            
            ВЫХОД:
            - Один законченный ответ бренда без служебных вставок.
    """
    bind = op.get_bind()
    session = Session(bind=bind)
    new_prompt = Prompt(prompt=prompt_text)
    session.add(new_prompt)
    session.commit()


def downgrade() -> None:
    """Downgrade schema."""
    # Удаляем записи с пустым промптом, вставленные этой миграцией
    op.execute(
        sa.text(
            """
            DELETE FROM prompts created_at >= NOW() - INTERVAL '1 hour'  -- удаляем только свежедобавленные
            """
        )
    )
