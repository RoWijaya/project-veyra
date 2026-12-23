from decimal import Decimal
from unittest import skipUnless
from uuid import uuid4

from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from .models import (
    Business,
    DatabaseAuditEvent,
    Order,
    OrderTender,
    PaymentConnection,
    Product,
    User,
)


@skipUnless(connection.vendor == "postgresql", "PostgreSQL trigger behavior requires PostgreSQL")
class DatabaseAuditTriggerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("database-audit@example.invalid", password="test-only")
        cls.business = Business.objects.create(
            owner=cls.user, name="Audit Test Cafe", slug=f"audit-{uuid4().hex[:12]}"
        )

    def records_for(self, table, record_id):
        return list(
            DatabaseAuditEvent.objects.filter(table_name=table, record_id=str(record_id)).order_by(
                "id"
            )
        )

    def test_insert_update_delete_are_audited_with_allowlisted_snapshots(self):
        product = Product.objects.create(
            business=self.business,
            name="Synthetic private product name",
            sku="synthetic-private-sku",
            description="synthetic private description",
            price=Decimal("12345.67"),
        )
        product_id = product.pk
        inserted = self.records_for("core_product", product_id)
        self.assertEqual([event.operation for event in inserted], ["INSERT"])
        self.assertEqual(inserted[0].business_id, self.business.pk)
        self.assertIsNone(inserted[0].old_values)
        self.assertEqual(inserted[0].new_values["active"], True)
        self.assertNotIn("name", inserted[0].new_values)
        self.assertNotIn("sku", inserted[0].new_values)
        self.assertNotIn("description", inserted[0].new_values)
        self.assertNotIn("price", inserted[0].new_values)

        Product.objects.filter(pk=product.pk).update(
            active=False, name="Another synthetic name", price=Decimal("98765.43")
        )
        updated = self.records_for("core_product", product_id)[-1]
        self.assertEqual(updated.operation, "UPDATE")
        self.assertTrue(updated.old_values["active"])
        self.assertFalse(updated.new_values["active"])
        self.assertNotIn("price", updated.old_values)
        self.assertNotIn("price", updated.new_values)

        product.delete()
        deleted = self.records_for("core_product", product_id)[-1]
        self.assertEqual(deleted.operation, "DELETE")
        self.assertIsNotNone(deleted.old_values)
        self.assertIsNone(deleted.new_values)

    def test_payment_credentials_and_financial_values_are_not_snapshotted(self):
        connection_record = PaymentConnection.objects.create(
            business=self.business,
            provider=PaymentConnection.Provider.MIDTRANS,
            environment=PaymentConnection.Environment.SANDBOX,
            merchant_id="synthetic-merchant-id",
            credentials_ciphertext="synthetic-never-real-secret",
        )
        event = self.records_for("core_paymentconnection", connection_record.pk)[0]
        self.assertEqual(event.business_id, self.business.pk)
        self.assertNotIn("credentials_ciphertext", event.new_values)
        self.assertNotIn("merchant_id", event.new_values)
        self.assertNotIn("synthetic-never-real-secret", str(event.new_values))

        order = Order.objects.create(
            business=self.business,
            total=Decimal("55555.00"),
            customer_email_snapshot="synthetic-customer@example.invalid",
        )
        OrderTender.objects.create(
            order=order,
            method=OrderTender.Method.CASH,
            amount=Decimal("55555.00"),
            cash_received=Decimal("60000.00"),
            change_due=Decimal("4445.00"),
            recorded_by=self.user,
        )
        tender_event = self.records_for(
            "core_ordertender", OrderTender.objects.get(order=order).pk
        )[0]
        self.assertEqual(tender_event.business_id, self.business.pk)
        self.assertEqual(tender_event.row_actor_id, self.user.pk)
        self.assertNotIn("amount", tender_event.new_values)
        self.assertNotIn("cash_received", tender_event.new_values)
        self.assertNotIn("reference", tender_event.new_values)

    def test_audit_table_is_not_recursively_audited_and_rejects_direct_insert(self):
        product = Product.objects.create(business=self.business, name="Synthetic product", price=1)
        before = DatabaseAuditEvent.objects.count()
        self.assertGreater(before, 0)
        self.assertFalse(
            DatabaseAuditEvent.objects.filter(table_name="core_databaseauditevent").exists()
        )

        with self.assertRaises(DatabaseError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO core_databaseauditevent (
                        table_name, operation, record_id, occurred_at, database_role, transaction_id
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    ["core_product", "INSERT", str(product.pk), timezone.now(), "test", 1],
                )
        self.assertEqual(DatabaseAuditEvent.objects.count(), before)

    def test_row_level_security_is_enabled_and_forced(self):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT relrowsecurity, relforcerowsecurity
                FROM pg_class
                WHERE oid = 'public.core_databaseauditevent'::regclass
                """
            )
            self.assertEqual(cursor.fetchone(), (True, True))
