# Appliance trust boundaries

Managed installations trust the private LAN (10.0.0.0/8) for discovery on
UDP 5420. This is intentional. The gateway drops discovery from other networks.
The API validates the public request schema before authentication. Invalid JSON
objects get a fixed 400 response. Reading inventory requires a valid session.

Only root runs the maintenance job. The operator role already has unrestricted
NOPASSWD sudo as root. The appliance never delegates a narrower sync privilege.

Each display belongs to one login UID. Verify cross-UID isolation separately on
each supported distribution. The package supplies the daemon's socket policy.
