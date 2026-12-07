// Keys shared by several entities, so they can invalidate each other
export const queryKeys = {
  familyUsers: ['family', 'users'] as const,
};
