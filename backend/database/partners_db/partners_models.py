from sqlalchemy import Column,Table,MetaData,String,Integer,Boolean,DateTime


metadata_obj = MetaData()

# Bloggers who advertise Veora with a promo code. Their terms are kept in the row, so changing
# the defaults in config.py doesn't change what was promised earlier.
partners_table = Table(
    "partners_table",
    metadata_obj,
    Column("code",String,primary_key=True),          # upper case, e.g. NEURO10
    Column("email",String,unique=True),              # lower case; the account with this email sees the partner page
    Column("discount",Integer),                      # % off the buyer's first plan payment
    Column("share_month",Integer),                   # % of a monthly payment for the partner
    Column("share_year",Integer),                    # % of a yearly payment
    Column("active",Boolean),
    Column("created_at",DateTime(timezone=True))
)

# One row per buyer: only the first plan payment counts.
partner_sales_table = Table(
    "partner_sales_table",
    metadata_obj,
    Column("payment_id",String,primary_key=True),    # YooKassa payment
    Column("code",String,index=True),
    Column("user_id",String,unique=True),            # the buyer
    Column("plan",String),
    Column("months",Integer),
    Column("amount",Integer),                        # rubles paid
    Column("commission",Integer),                    # rubles for the partner
    Column("refunded",Boolean),                      # the buyer got the money back: nothing to pay
    Column("created_at",DateTime(timezone=True)),
    Column("paid_out_at",DateTime(timezone=True))    # when the partner was paid; empty: not yet
)
