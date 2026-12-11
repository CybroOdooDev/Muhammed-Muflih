# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
import json


def migrate(cr, version):
    """Backfill survey_question_id on existing customer_question rows before NOT NULL is applied."""
    cr.execute("SELECT to_regclass('customer_question'), to_regclass('survey_question')")
    cq_table, sq_table = cr.fetchone()
    if not cq_table or not sq_table:
        return

    cr.execute("""
        SELECT 1
          FROM information_schema.columns
         WHERE table_name = 'customer_question'
           AND column_name = 'survey_question_id'
    """)
    if not cr.fetchone():
        cr.execute("ALTER TABLE customer_question ADD COLUMN survey_question_id integer")

    cr.execute("SELECT code FROM res_lang WHERE active = TRUE ORDER BY id LIMIT 1")
    lang_row = cr.fetchone()
    lang_code = lang_row[0] if lang_row else 'en_US'

    cr.execute("""
        SELECT id, sequence, question, is_required, create_uid, write_uid, create_date, write_date
          FROM customer_question
         WHERE survey_question_id IS NULL
    """)
    for cq_id, sequence, question, is_required, create_uid, write_uid, create_date, write_date in cr.fetchall():
        text = question or 'Question'
        title_json = json.dumps({'en_US': text, lang_code: text})
        cr.execute("""
            INSERT INTO survey_question (
                title, sequence, is_page, question_type, constr_mandatory,
                scale_min, scale_max, matrix_subtype,
                create_uid, write_uid, create_date, write_date
            )
            VALUES (%s::jsonb, %s, FALSE, 'text_box', %s, 0, 10, 'simple', %s, %s, %s, %s)
            RETURNING id
        """, (
            title_json,
            sequence if sequence is not None else 10,
            bool(is_required),
            create_uid,
            write_uid,
            create_date,
            write_date,
        ))
        sq_id = cr.fetchone()[0]
        cr.execute("UPDATE customer_question SET survey_question_id = %s WHERE id = %s", (sq_id, cq_id))

