-- FareFair 001_init (PostgreSQL). Generated from the SQLAlchemy models; money is integer minor units (paise), timestamps are UTC.


CREATE TABLE airlines (
	code VARCHAR(3) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	country VARCHAR(2), 
	PRIMARY KEY (code)
)

;


CREATE TABLE airports (
	iata VARCHAR(3) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	city VARCHAR(80) NOT NULL, 
	city_code VARCHAR(3), 
	country VARCHAR(2) NOT NULL, 
	country_name VARCHAR(60) NOT NULL, 
	timezone VARCHAR(40) NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	tags JSON NOT NULL, 
	nearby JSON NOT NULL, 
	PRIMARY KEY (iata)
)

;

CREATE INDEX ix_airports_city ON airports (city);

CREATE TABLE auth_tokens (
	id SERIAL NOT NULL, 
	purpose VARCHAR(20) NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	used BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE INDEX ix_auth_tokens_subject ON auth_tokens (subject);

CREATE TABLE banners (
	id SERIAL NOT NULL, 
	title VARCHAR(120) NOT NULL, 
	body VARCHAR(300) NOT NULL, 
	link VARCHAR(200), 
	kind VARCHAR(20) NOT NULL, 
	active BOOLEAN NOT NULL, 
	starts_at TIMESTAMP WITH TIME ZONE, 
	ends_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id)
)

;


CREATE TABLE coupons (
	id SERIAL NOT NULL, 
	code VARCHAR(30) NOT NULL, 
	description VARCHAR(200) NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	value INTEGER NOT NULL, 
	max_discount INTEGER, 
	min_spend INTEGER NOT NULL, 
	first_booking_only BOOLEAN NOT NULL, 
	student_only BOOLEAN NOT NULL, 
	routes JSON NOT NULL, 
	airlines JSON NOT NULL, 
	valid_from TIMESTAMP WITH TIME ZONE, 
	valid_to TIMESTAMP WITH TIME ZONE, 
	usage_limit INTEGER, 
	per_user_limit INTEGER NOT NULL, 
	budget INTEGER, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
)

;


CREATE TABLE journeys (
	id SERIAL NOT NULL, 
	fingerprint VARCHAR(64) NOT NULL, 
	origin VARCHAR(3) NOT NULL, 
	destination VARCHAR(3) NOT NULL, 
	departure_utc TIMESTAMP WITH TIME ZONE NOT NULL, 
	arrival_utc TIMESTAMP WITH TIME ZONE NOT NULL, 
	duration_minutes INTEGER NOT NULL, 
	stops INTEGER NOT NULL, 
	cabin VARCHAR(20) NOT NULL, 
	journey_type VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (fingerprint)
)

;

CREATE INDEX ix_journeys_origin ON journeys (origin);
CREATE INDEX ix_journeys_departure_utc ON journeys (departure_utc);
CREATE INDEX ix_journeys_destination ON journeys (destination);

CREATE TABLE suppliers (
	id SERIAL NOT NULL, 
	key VARCHAR(40) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	supplier_type VARCHAR(30) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	is_simulated BOOLEAN NOT NULL, 
	capabilities JSON NOT NULL, 
	trust_factors JSON NOT NULL, 
	evidence_count INTEGER NOT NULL, 
	cache_ttl_seconds INTEGER NOT NULL, 
	encrypted_credentials TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (key)
)

;


CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(200) NOT NULL, 
	password_hash VARCHAR(300), 
	name VARCHAR(120) NOT NULL, 
	phone VARCHAR(20), 
	role VARCHAR(20) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	is_student BOOLEAN NOT NULL, 
	preferences JSON NOT NULL, 
	loyalty_points INTEGER NOT NULL, 
	referral_code VARCHAR(12), 
	referred_by INTEGER, 
	mfa_secret VARCHAR(64), 
	mfa_enabled BOOLEAN NOT NULL, 
	google_sub VARCHAR(64), 
	whatsapp_number VARCHAR(20), 
	whatsapp_verified_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (phone), 
	UNIQUE (referral_code), 
	FOREIGN KEY(referred_by) REFERENCES users (id), 
	UNIQUE (google_sub)
)

;

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE webhook_events (
	event_id VARCHAR(60) NOT NULL, 
	provider VARCHAR(20) NOT NULL, 
	payload JSON NOT NULL, 
	received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (event_id)
)

;


CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	actor_id INTEGER, 
	actor_role VARCHAR(20), 
	action VARCHAR(60) NOT NULL, 
	entity VARCHAR(40), 
	entity_id VARCHAR(40), 
	detail JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
)

;

CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE bookings (
	id SERIAL NOT NULL, 
	reference VARCHAR(10) NOT NULL, 
	idempotency_key VARCHAR(80), 
	user_id INTEGER, 
	status VARCHAR(20) NOT NULL, 
	payment_status VARCHAR(20) NOT NULL, 
	is_simulated BOOLEAN NOT NULL, 
	pnr VARCHAR(10), 
	currency VARCHAR(3) NOT NULL, 
	fare_total INTEGER NOT NULL, 
	addons_total INTEGER NOT NULL, 
	seats_total INTEGER NOT NULL, 
	discount_total INTEGER NOT NULL, 
	grand_total INTEGER NOT NULL, 
	coupon_code VARCHAR(30), 
	contact_email VARCHAR(200) NOT NULL, 
	contact_phone VARCHAR(20) NOT NULL, 
	gst_details JSON, 
	terms_accepted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	hold_expires_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (idempotency_key), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_bookings_status ON bookings (status);
CREATE INDEX ix_bookings_user_id ON bookings (user_id);
CREATE INDEX ix_bookings_created_at ON bookings (created_at);
CREATE UNIQUE INDEX ix_bookings_reference ON bookings (reference);

CREATE TABLE fare_products (
	id SERIAL NOT NULL, 
	journey_id INTEGER NOT NULL, 
	fingerprint VARCHAR(64) NOT NULL, 
	cabin VARCHAR(20) NOT NULL, 
	fare_family VARCHAR(40) NOT NULL, 
	checked_bag_kg INTEGER NOT NULL, 
	cabin_bag_kg INTEGER NOT NULL, 
	refundable BOOLEAN NOT NULL, 
	cancellation_fee_minor INTEGER, 
	change_fee_minor INTEGER, 
	meals_included BOOLEAN NOT NULL, 
	seat_selection_included BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(journey_id) REFERENCES journeys (id), 
	UNIQUE (fingerprint)
)

;

CREATE INDEX ix_fare_products_journey_id ON fare_products (journey_id);

CREATE TABLE flight_segments (
	id SERIAL NOT NULL, 
	journey_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	origin VARCHAR(3) NOT NULL, 
	destination VARCHAR(3) NOT NULL, 
	departure_utc TIMESTAMP WITH TIME ZONE NOT NULL, 
	arrival_utc TIMESTAMP WITH TIME ZONE NOT NULL, 
	marketing_carrier VARCHAR(3) NOT NULL, 
	operating_carrier VARCHAR(3) NOT NULL, 
	flight_number VARCHAR(8) NOT NULL, 
	aircraft VARCHAR(30), 
	origin_terminal VARCHAR(6), 
	destination_terminal VARCHAR(6), 
	PRIMARY KEY (id), 
	FOREIGN KEY(journey_id) REFERENCES journeys (id)
)

;

CREATE INDEX ix_flight_segments_journey_id ON flight_segments (journey_id);

CREATE TABLE group_trips (
	id SERIAL NOT NULL, 
	owner_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	origin VARCHAR(3), 
	destination VARCHAR(3), 
	target_date VARCHAR(10), 
	share_code VARCHAR(12) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	UNIQUE (share_code)
)

;


CREATE TABLE notifications (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	channel VARCHAR(10) NOT NULL, 
	"to" VARCHAR(200), 
	kind VARCHAR(40) NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	body TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE TABLE oauth_identities (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	provider VARCHAR(20) NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_oauth_identity UNIQUE (provider, subject), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_oauth_identities_user_id ON oauth_identities (user_id);

CREATE TABLE price_alerts (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	origin VARCHAR(3) NOT NULL, 
	destination VARCHAR(3) NOT NULL, 
	departure_date VARCHAR(10) NOT NULL, 
	adults INTEGER NOT NULL, 
	cabin VARCHAR(20) NOT NULL, 
	target_price INTEGER NOT NULL, 
	notify_email BOOLEAN NOT NULL, 
	notify_sms BOOLEAN NOT NULL, 
	notify_whatsapp BOOLEAN NOT NULL, 
	active BOOLEAN NOT NULL, 
	last_price INTEGER, 
	last_checked_at TIMESTAMP WITH TIME ZONE, 
	triggered_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_price_alerts_user_id ON price_alerts (user_id);

CREATE TABLE price_history (
	id SERIAL NOT NULL, 
	route VARCHAR(7) NOT NULL, 
	departure_date VARCHAR(10) NOT NULL, 
	journey_id INTEGER, 
	supplier_id INTEGER, 
	observed_price INTEGER NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	is_simulated BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(journey_id) REFERENCES journeys (id), 
	FOREIGN KEY(supplier_id) REFERENCES suppliers (id)
)

;

CREATE INDEX ix_price_history_observed_at ON price_history (observed_at);
CREATE INDEX ix_price_history_route ON price_history (route);
CREATE INDEX ix_price_history_departure_date ON price_history (departure_date);

CREATE TABLE saved_passengers (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	first_name VARCHAR(60) NOT NULL, 
	middle_name VARCHAR(60), 
	last_name VARCHAR(60) NOT NULL, 
	date_of_birth DATE NOT NULL, 
	gender VARCHAR(10), 
	nationality VARCHAR(2), 
	passport_number_enc TEXT, 
	passport_expiry DATE, 
	frequent_flyer VARCHAR(30), 
	consent_given_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_saved_passengers_user_id ON saved_passengers (user_id);

CREATE TABLE saved_searches (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	params JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_saved_searches_user_id ON saved_searches (user_id);

CREATE TABLE search_requests (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	origin VARCHAR(3) NOT NULL, 
	destination VARCHAR(3) NOT NULL, 
	departure_date VARCHAR(10) NOT NULL, 
	return_date VARCHAR(10), 
	adults INTEGER NOT NULL, 
	children INTEGER NOT NULL, 
	infants INTEGER NOT NULL, 
	cabin VARCHAR(20) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_search_requests_destination ON search_requests (destination);
CREATE INDEX ix_search_requests_origin ON search_requests (origin);

CREATE TABLE supplier_api_logs (
	id SERIAL NOT NULL, 
	supplier_id INTEGER NOT NULL, 
	operation VARCHAR(30) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	latency_ms INTEGER NOT NULL, 
	result_count INTEGER NOT NULL, 
	error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(supplier_id) REFERENCES suppliers (id)
)

;

CREATE INDEX ix_supplier_api_logs_supplier_id ON supplier_api_logs (supplier_id);
CREATE INDEX ix_supplier_api_logs_created_at ON supplier_api_logs (created_at);

CREATE TABLE supplier_terms (
	id SERIAL NOT NULL, 
	supplier_id INTEGER NOT NULL, 
	may_display_alongside_competitors BOOLEAN NOT NULL, 
	may_cache BOOLEAN NOT NULL, 
	max_cache_seconds INTEGER NOT NULL, 
	may_store_raw_response BOOLEAN NOT NULL, 
	may_redistribute BOOLEAN NOT NULL, 
	attribution_required VARCHAR(200), 
	notes TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (supplier_id), 
	FOREIGN KEY(supplier_id) REFERENCES suppliers (id)
)

;


CREATE TABLE support_tickets (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	email VARCHAR(200) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	priority VARCHAR(10) NOT NULL, 
	booking_reference VARCHAR(12), 
	subject VARCHAR(200) NOT NULL, 
	message TEXT NOT NULL, 
	attachments JSON NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	assigned_to INTEGER, 
	outcome TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(assigned_to) REFERENCES users (id)
)

;

CREATE INDEX ix_support_tickets_user_id ON support_tickets (user_id);

CREATE TABLE booking_passengers (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	type VARCHAR(10) NOT NULL, 
	first_name VARCHAR(60) NOT NULL, 
	middle_name VARCHAR(60), 
	last_name VARCHAR(60) NOT NULL, 
	date_of_birth DATE NOT NULL, 
	gender VARCHAR(10), 
	nationality VARCHAR(2), 
	passport_number_enc TEXT, 
	passport_expiry DATE, 
	frequent_flyer VARCHAR(30), 
	special_requests JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id)
)

;

CREATE INDEX ix_booking_passengers_booking_id ON booking_passengers (booking_id);

CREATE TABLE coupon_usage (
	id SERIAL NOT NULL, 
	coupon_id INTEGER NOT NULL, 
	user_id INTEGER, 
	booking_id INTEGER NOT NULL, 
	discount INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(coupon_id) REFERENCES coupons (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id)
)

;

CREATE INDEX ix_coupon_usage_coupon_id ON coupon_usage (coupon_id);

CREATE TABLE group_members (
	id SERIAL NOT NULL, 
	group_id INTEGER NOT NULL, 
	user_id INTEGER, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(200), 
	preferences JSON NOT NULL, 
	details_complete BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(group_id) REFERENCES group_trips (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_group_members_group_id ON group_members (group_id);

CREATE TABLE loyalty_transactions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	points INTEGER NOT NULL, 
	reason VARCHAR(60) NOT NULL, 
	booking_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id)
)

;

CREATE INDEX ix_loyalty_transactions_user_id ON loyalty_transactions (user_id);

CREATE TABLE payments (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	idempotency_key VARCHAR(80) NOT NULL, 
	provider VARCHAR(20) NOT NULL, 
	method VARCHAR(20) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	amount INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	provider_ref VARCHAR(60), 
	failure_reason VARCHAR(200), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	UNIQUE (idempotency_key)
)

;

CREATE INDEX ix_payments_booking_id ON payments (booking_id);

CREATE TABLE search_supplier_results (
	id SERIAL NOT NULL, 
	search_id INTEGER NOT NULL, 
	supplier_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	result_count INTEGER NOT NULL, 
	latency_ms INTEGER NOT NULL, 
	error VARCHAR(300), 
	PRIMARY KEY (id), 
	FOREIGN KEY(search_id) REFERENCES search_requests (id), 
	FOREIGN KEY(supplier_id) REFERENCES suppliers (id)
)

;

CREATE INDEX ix_search_supplier_results_search_id ON search_supplier_results (search_id);

CREATE TABLE supplier_offers (
	id SERIAL NOT NULL, 
	fare_product_id INTEGER NOT NULL, 
	supplier_id INTEGER NOT NULL, 
	pax_key VARCHAR(12) NOT NULL, 
	seller_name VARCHAR(80) NOT NULL, 
	seller_type VARCHAR(30) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	base_fare INTEGER NOT NULL, 
	taxes INTEGER NOT NULL, 
	supplier_fee INTEGER NOT NULL, 
	payment_fee INTEGER NOT NULL, 
	other_mandatory_fees INTEGER NOT NULL, 
	total_price INTEGER NOT NULL, 
	booking_url VARCHAR(500), 
	supplier_ref VARCHAR(200), 
	last_checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_verified_at TIMESTAMP WITH TIME ZONE, 
	verification_status VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (fare_product_id, supplier_id, seller_name, pax_key), 
	FOREIGN KEY(fare_product_id) REFERENCES fare_products (id), 
	FOREIGN KEY(supplier_id) REFERENCES suppliers (id)
)

;

CREATE INDEX ix_supplier_offers_fare_product_id ON supplier_offers (fare_product_id);
CREATE INDEX ix_supplier_offers_total_price ON supplier_offers (total_price);
CREATE INDEX ix_supplier_offers_supplier_id ON supplier_offers (supplier_id);

CREATE TABLE booking_addons (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	passenger_id INTEGER, 
	code VARCHAR(30) NOT NULL, 
	label VARCHAR(80) NOT NULL, 
	price INTEGER NOT NULL, 
	refundable BOOLEAN NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	FOREIGN KEY(passenger_id) REFERENCES booking_passengers (id)
)

;

CREATE INDEX ix_booking_addons_booking_id ON booking_addons (booking_id);

CREATE TABLE booking_items (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	offer_id INTEGER NOT NULL, 
	journey_id INTEGER NOT NULL, 
	leg_index INTEGER NOT NULL, 
	price INTEGER NOT NULL, 
	snapshot JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	FOREIGN KEY(offer_id) REFERENCES supplier_offers (id), 
	FOREIGN KEY(journey_id) REFERENCES journeys (id)
)

;

CREATE INDEX ix_booking_items_booking_id ON booking_items (booking_id);

CREATE TABLE price_verification_events (
	id SERIAL NOT NULL, 
	offer_id INTEGER NOT NULL, 
	old_total INTEGER NOT NULL, 
	new_total INTEGER, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(offer_id) REFERENCES supplier_offers (id)
)

;

CREATE INDEX ix_price_verification_events_offer_id ON price_verification_events (offer_id);

CREATE TABLE refunds (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	payment_id INTEGER, 
	amount INTEGER NOT NULL, 
	cancellation_fee INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	breakdown JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	FOREIGN KEY(payment_id) REFERENCES payments (id)
)

;

CREATE INDEX ix_refunds_booking_id ON refunds (booking_id);

CREATE TABLE search_offers (
	search_id INTEGER NOT NULL, 
	offer_id INTEGER NOT NULL, 
	PRIMARY KEY (search_id, offer_id), 
	FOREIGN KEY(search_id) REFERENCES search_requests (id) ON DELETE CASCADE, 
	FOREIGN KEY(offer_id) REFERENCES supplier_offers (id) ON DELETE CASCADE
)

;


CREATE TABLE seat_assignments (
	id SERIAL NOT NULL, 
	booking_id INTEGER NOT NULL, 
	passenger_id INTEGER NOT NULL, 
	journey_id INTEGER NOT NULL, 
	segment_position INTEGER NOT NULL, 
	seat VARCHAR(4) NOT NULL, 
	price INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_seat_once UNIQUE (journey_id, segment_position, seat), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	FOREIGN KEY(passenger_id) REFERENCES booking_passengers (id), 
	FOREIGN KEY(journey_id) REFERENCES journeys (id)
)

;

CREATE INDEX ix_seat_booking ON seat_assignments (booking_id);