"""Create a local one-use invitation, or revoke sessions. Never send invitations."""
import argparse
import os
import re
from pathlib import Path
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from astropaperhub.auth import issue_invitation
from astropaperhub.db import engine
from astropaperhub.models import User, LoginInvitation, LoginSession


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('handle', help='lowercase letters, digits, underscores or hyphens; 1-40 chars')
    parser.add_argument('--revoke', action='store_true', help='revoke all sessions and invitations for this user')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,39}', args.handle):
        parser.error('Invalid handle')
    directory = Path('.local/invitations')
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = directory / (args.handle + '.txt')
    with Session(engine) as session, session.begin():
        if args.revoke:
            user = session.scalar(select(User).where(User.handle == args.handle))
            if user is None:
                raise ValueError('Unknown user')
            for model in (LoginInvitation, LoginSession):
                session.execute(delete(model).where(model.user_id == user.id))
            destination.unlink(missing_ok=True)
        else:
            token = issue_invitation(session, args.handle)
            with os.fdopen(os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(token + '\n')
    print('Access revoked' if args.revoke else f'One-use invitation (24h) saved to {destination}; treat it as a login credential.')


if __name__ == '__main__':
    main()
